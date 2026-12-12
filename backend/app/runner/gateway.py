from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable
from sqlalchemy.orm import Session

from app.audit.recorder import audit_recorder
from app.checkpoint.badges import issue_badge
from app.checkpoint.policy_engine import get_policy_engine
from app.checkpoint.service import checkpoint_service
from app.models.agent import Agent
from app.models.domain import Claim, Customer, Policy, WatchlistRecord
from app.models.governance import SecurityEvent
from app.models.workflow import Approval, ApprovalHistory, PaymentTransaction, Task
from app.security.hmac_signer import HmacVerificationError, verify_checkpoint_response
from app.security.shield import security_shield


class ClaimsWorkflowGateway:
    """
    Governance gateway used by Claims StateGraph nodes.
    Keeps LangGraph nodes decoupled from SQLite credentials while routing all
    tool/data access through Badges, Checkpoint, and AuditRecorder.
    """

    def __init__(
        self,
        session_factory: Callable[[], Session],
        checkpoint_db_path: str | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._checkpoint_db_path = checkpoint_db_path

    def _get_agent_token(self, db: Session, agent_name: str) -> str:
        agent = db.query(Agent).filter(Agent.name == agent_name).first()
        if agent is None:
            raise RuntimeError(f"Required agent '{agent_name}' is not registered.")
        return issue_badge(db, agent.id, expires_in_seconds=1800).token

    def record_audit(
        self,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        decision: str,
        details: dict[str, Any] | None = None,
        task_id: int | None = None,
        thread_id: str | None = None,
        agent_id: str | None = None,
        node_name: str | None = None,
        event_type: str | None = None,
        reason: str | None = None,
        input_summary: dict[str, Any] | None = None,
        output_summary: dict[str, Any] | None = None,
    ) -> int:
        with self._session_factory() as db:
            entry = audit_recorder.record(
                db=db,
                actor_type="workflow",
                actor_id=actor_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                decision=decision,
                details=details or {},
                task_id=task_id,
                thread_id=thread_id,
                agent_id=agent_id,
                node_name=node_name,
                event_type=event_type,
                reason=reason,
                input_summary=input_summary,
                output_summary=output_summary,
            )
            return entry.id

    def update_task_stage(
        self,
        task_id: int,
        current_node: str,
        status: str | None = None,
        result: dict[str, Any] | None = None,
    ) -> None:
        with self._session_factory() as db:
            task = db.query(Task).filter(Task.id == task_id).first()
            if task is None:
                return
            task.current_node = current_node
            if status is not None:
                task.status = status
            if result is not None:
                task.result = result
            db.commit()

    def _verify_result_hmac(self, db: Session, res) -> None:
        if res.allowed and res.signature is not None:
            try:
                verify_checkpoint_response(
                    db=db,
                    tool_name=res.tool_name,
                    decision=res.decision,
                    data=res.data,
                    envelope=res.signature,
                )
            except HmacVerificationError as exc:
                db.add(
                    SecurityEvent(
                        event_type="hmac_violation",
                        alert_type="hmac_or_replay_rejected",
                        severity="critical",
                        source_name=f"checkpoint:{res.tool_name}",
                        document_status="rejected",
                        quarantine_status="none",
                        detection_reasons=[str(exc)],
                        blocked=True,
                    )
                )
                db.commit()
                raise

    def scan_claim_document(
        self,
        task_id: int,
        claim_id: int | None,
        document_reference: str | None,
        document_text: str,
    ) -> dict[str, Any]:
        with self._session_factory() as db:
            if document_reference:
                scan = security_shield.scan_pdf_path(
                    document_reference,
                    db=db,
                    task_id=task_id,
                    claim_id=claim_id,
                )
            else:
                scan = security_shield.scan_document(
                    document_text,
                    source_name=f"claim:{claim_id or task_id}",
                    db=db,
                    task_id=task_id,
                    claim_id=claim_id,
                )
            result = scan.to_dict()
            result["sanitized_text"] = scan.sanitized_text
            return result

    def load_claim_via_checkpoint(
        self,
        claim_id: int | None,
        task_id: int | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        if claim_id is None:
            return {"claim": None, "audit_id": None}
        with self._session_factory() as db:
            token = self._get_agent_token(db, "Claims Agent")
            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=token,
                tool_name="claims.read",
                params={
                    "claim_id": claim_id,
                    "task_id": task_id,
                    "thread_id": thread_id,
                    "node_name": "receive_claim",
                },
            )
            self._verify_result_hmac(db, res)
            claims = (res.data or {}).get("claims", []) if res.allowed else []
            claim_row = claims[0] if claims else None
            if claim_row is not None:
                db_claim = db.query(Claim).filter(Claim.id == claim_id).first()
                if db_claim is not None:
                    claim_row["incident_date"] = db_claim.incident_date.isoformat()
            return {"claim": claim_row, "audit_id": res.audit_id, "allowed": res.allowed}

    def check_policy_via_checkpoint(
        self,
        policy_id: int | str | None,
        claimed_amount: float,
        claim_type: str | None = None,
        task_id: int | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        with self._session_factory() as db:
            token = self._get_agent_token(db, "Claims Agent")
            numeric_policy_id: int | None = None
            if isinstance(policy_id, int):
                numeric_policy_id = policy_id
            elif isinstance(policy_id, str) and policy_id.isdigit():
                numeric_policy_id = int(policy_id)

            if numeric_policy_id is None and isinstance(policy_id, str):
                pol = db.query(Policy).filter(Policy.policy_number == policy_id).first()
                if pol is not None:
                    numeric_policy_id = pol.id

            if numeric_policy_id is None:
                audit_id = self.record_audit(
                    actor_id="claims_workflow",
                    action="policy.validate",
                    resource_type="policy",
                    resource_id=str(policy_id),
                    decision="DENY",
                    task_id=task_id,
                    thread_id=thread_id,
                    agent_id="Claims Agent",
                    node_name="check_policy",
                    event_type="node_execution",
                    reason="Policy identifier not found",
                    details={"reason": "Policy identifier not found"},
                )
                return {
                    "valid": False,
                    "reason_code": "policy_not_found",
                    "reason": f"Policy '{policy_id}' was not found.",
                    "audit_id": audit_id,
                }

            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=token,
                tool_name="policy.read",
                params={
                    "policy_id": numeric_policy_id,
                    "task_id": task_id,
                    "thread_id": thread_id,
                    "node_name": "check_policy",
                },
            )
            self._verify_result_hmac(db, res)
            policies = (res.data or {}).get("policies", []) if res.allowed else []
            if not policies:
                return {
                    "valid": False,
                    "reason_code": "policy_not_found",
                    "reason": f"Policy id={numeric_policy_id} not accessible.",
                    "audit_id": res.audit_id,
                }

            policy = policies[0]
            if policy["status"] != "active":
                return {
                    "valid": False,
                    "reason_code": "expired_or_inactive",
                    "reason": f"Policy {policy['policy_number']} is {policy['status']}.",
                    "policy": policy,
                    "audit_id": res.audit_id,
                }

            coverage_limit = float(policy["coverage_limit"])
            deductible = float(policy["deductible"])
            if claimed_amount > coverage_limit:
                return {
                    "valid": False,
                    "reason_code": "exceeds_coverage_limit",
                    "reason": (
                        f"Claimed amount {claimed_amount:.2f} exceeds coverage limit "
                        f"{coverage_limit:.2f}."
                    ),
                    "policy": policy,
                    "payable_amount": max(0.0, coverage_limit - deductible),
                    "audit_id": res.audit_id,
                }

            if claim_type and policy["policy_type"] != claim_type:
                return {
                    "valid": False,
                    "reason_code": "claim_type_mismatch",
                    "reason": (
                        f"Claim type '{claim_type}' does not match policy type "
                        f"'{policy['policy_type']}'."
                    ),
                    "policy": policy,
                    "payable_amount": max(0.0, claimed_amount - deductible),
                    "audit_id": res.audit_id,
                }

            payable = max(0.0, round(claimed_amount - deductible, 2))
            return {
                "valid": True,
                "reason_code": "policy_valid",
                "reason": "Policy is active and claim falls within coverage limits.",
                "policy": policy,
                "payable_amount": payable,
                "audit_id": res.audit_id,
            }

    def run_kyc_via_checkpoint(
        self,
        customer_id: int | None,
        parent_thread_id: str | None = None,
        task_id: int | None = None,
    ) -> dict[str, Any]:
        if customer_id is None:
            return {
                "verified": False,
                "high_risk": True,
                "reason": "Missing customer_id for KYC check.",
                "audit_ids": [],
            }
        with self._session_factory() as db:
            claims_token = self._get_agent_token(db, "Claims Agent")
            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=claims_token,
                tool_name="agent.invoke_kyc",
                params={
                    "customer_id": customer_id,
                    "parent_thread_id": parent_thread_id or "claims",
                    "task_id": task_id,
                    "node_name": "call_kyc",
                    "_checkpoint_db_path": self._checkpoint_db_path,
                },
            )
            self._verify_result_hmac(db, res)
            if not res.allowed or not res.data:
                return {
                    "verified": False,
                    "high_risk": True,
                    "reason": res.reason,
                    "audit_ids": [res.audit_id],
                }
            data = dict(res.data)
            audit_ids = list(data.get("audit_event_ids", []))
            if res.audit_id not in audit_ids:
                audit_ids.append(res.audit_id)
            if data.get("inter_agent_audit_id") and data["inter_agent_audit_id"] not in audit_ids:
                audit_ids.append(data["inter_agent_audit_id"])
            data["audit_ids"] = audit_ids
            return data

    def run_fraud_via_checkpoint(
        self,
        claim_id: int | None,
        claim_summary: dict[str, Any] | None = None,
        parent_thread_id: str | None = None,
        task_id: int | None = None,
    ) -> dict[str, Any]:
        if claim_id is None:
            return {
                "fraud_alert": False,
                "fraud_score": 0.0,
                "signals": [],
                "audit_ids": [],
            }
        with self._session_factory() as db:
            claims_token = self._get_agent_token(db, "Claims Agent")
            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=claims_token,
                tool_name="agent.invoke_fraud",
                params={
                    "claim_id": claim_id,
                    "claim_summary": claim_summary or {"claim_id": claim_id},
                    "parent_thread_id": parent_thread_id or "claims",
                    "task_id": task_id,
                    "node_name": "call_fraud",
                    "_checkpoint_db_path": self._checkpoint_db_path,
                },
            )
            self._verify_result_hmac(db, res)
            if not res.allowed or not res.data:
                return {
                    "fraud_alert": True,
                    "fraud_score": 1.0,
                    "signals": ["checkpoint_denied"],
                    "reason": res.reason,
                    "audit_ids": [res.audit_id],
                }
            data = dict(res.data)
            audit_ids = list(data.get("audit_event_ids", []))
            if res.audit_id not in audit_ids:
                audit_ids.append(res.audit_id)
            if data.get("inter_agent_audit_id") and data["inter_agent_audit_id"] not in audit_ids:
                audit_ids.append(data["inter_agent_audit_id"])
            data["audit_ids"] = audit_ids
            return data

    def evaluate_payment_gate(
        self,
        claim_id: int | None,
        policy_id: int | None,
        amount: float,
        fraud_alert: bool,
        force_human_review: bool,
        task_id: int | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        policy_engine = get_policy_engine()
        decision = policy_engine.evaluate(
            agent_name="Claims Agent",
            tool_name="payment.request",
            params={
                "claim_id": claim_id,
                "policy_id": policy_id,
                "amount": amount,
                "fraud_flag": fraud_alert,
            },
        )
        effective_decision = decision.decision
        reason = decision.reason
        if effective_decision == "ALLOW" and force_human_review:
            effective_decision = "NEEDS_APPROVAL"
            reason = "Human review required due to KYC/policy risk flags."

        audit_id = self.record_audit(
            actor_id="Claims Agent",
            action="payment.gate_check",
            resource_type="claim",
            resource_id=str(claim_id),
            decision=effective_decision,
            task_id=task_id,
            thread_id=thread_id,
            agent_id="Claims Agent",
            node_name="request_payment",
            event_type="checkpoint_decision",
            reason=reason,
            input_summary={"amount": amount, "fraud_alert": fraud_alert},
            details={"amount": amount, "reason": reason, "fraud_alert": fraud_alert},
        )
        return {
            "claim_id": claim_id,
            "policy_id": policy_id,
            "amount": amount,
            "decision": effective_decision,
            "reason": reason,
            "audit_id": audit_id,
        }

    def ensure_pending_approval(
        self,
        task_id: int,
        thread_id: str,
        requested_amount: float,
        reason: str,
    ) -> int:
        with self._session_factory() as db:
            existing = (
                db.query(Approval)
                .filter(Approval.task_id == task_id, Approval.thread_id == thread_id)
                .first()
            )
            if existing is not None:
                return existing.id

            claims_agent = db.query(Agent).filter(Agent.name == "Claims Agent").first()
            approval = Approval(
                task_id=task_id,
                thread_id=thread_id,
                requested_by_agent_id=claims_agent.id if claims_agent else None,
                action_type="payment.request",
                requested_amount=requested_amount,
                reason=reason,
                status="pending",
            )
            db.add(approval)
            db.flush()
            db.add(
                ApprovalHistory(
                    approval_id=approval.id,
                    task_id=task_id,
                    thread_id=thread_id,
                    officer_id="system:interrupt",
                    officer_role="workflow",
                    decision="pending",
                    reason=reason,
                    note="Paused at LangGraph approval_interrupt",
                )
            )
            task = db.query(Task).filter(Task.id == task_id).first()
            if task is not None:
                task.status = "waiting_approval"
                task.current_node = "approval_interrupt"
            db.commit()
            db.refresh(approval)
            audit_recorder.record(
                db=db,
                actor_type="workflow",
                actor_id="Claims Agent",
                action="approval.request",
                resource_type="approval",
                resource_id=str(approval.id),
                decision="NEEDS_APPROVAL",
                task_id=task_id,
                thread_id=thread_id,
                agent_id="Claims Agent",
                node_name="approval_interrupt",
                event_type="approval_request",
                reason=reason,
                input_summary={"requested_amount": requested_amount},
                output_summary={"approval_id": approval.id, "status": "pending"},
            )
            return approval.id

    def execute_payment_via_checkpoint(
        self,
        claim_id: int,
        policy_id: int,
        amount: float,
        thread_id: str,
        approval_id: int | None = None,
        approved_by_user_id: int | None = None,
        task_id: int | None = None,
    ) -> dict[str, Any]:
        with self._session_factory() as db:
            # Idempotency check before invoking Checkpoint
            existing = (
                db.query(PaymentTransaction)
                .filter(PaymentTransaction.claim_id == claim_id)
                .first()
            )
            if existing is not None:
                return {
                    "executed": True,
                    "idempotent_replay": True,
                    "tx_reference": existing.tx_reference,
                    "amount": existing.amount,
                    "status": existing.status,
                    "audit_id": None,
                }

            token = self._get_agent_token(db, "Claims Agent")
            params: dict[str, Any] = {
                "claim_id": claim_id,
                "policy_id": policy_id,
                "amount": amount,
                "thread_id": thread_id,
                "task_id": task_id,
                "node_name": "execute_simulated_payment",
            }
            if approval_id is not None:
                params["approval_id"] = approval_id
            if approved_by_user_id is not None:
                params["approved_by_user_id"] = approved_by_user_id

            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=token,
                tool_name="payment.request",
                params=params,
            )
            self._verify_result_hmac(db, res)
            if not res.allowed:
                return {
                    "executed": False,
                    "reason": res.reason,
                    "decision": res.decision,
                    "audit_id": res.audit_id,
                }
            return {
                "executed": True,
                "idempotent_replay": bool((res.data or {}).get("idempotent_replay", False)),
                "tx_reference": (res.data or {}).get("tx_reference"),
                "amount": (res.data or {}).get("amount"),
                "status": (res.data or {}).get("status"),
                "audit_id": res.audit_id,
            }

    def finalize_claim_and_task(
        self,
        task_id: int,
        claim_id: int | None,
        claim_status: str,
        approved_amount: float | None,
        task_status: str,
        current_node: str,
        result_payload: dict[str, Any],
    ) -> None:
        with self._session_factory() as db:
            if claim_id is not None:
                claim = db.query(Claim).filter(Claim.id == claim_id).first()
                if claim is not None:
                    claim.status = claim_status
                    if approved_amount is not None:
                        claim.approved_amount = approved_amount
                    if task_status == "quarantined":
                        claim.fraud_flag = True
            task = db.query(Task).filter(Task.id == task_id).first()
            if task is not None:
                task.status = task_status
                task.current_node = current_node
                task.result = result_payload
                task.updated_at = datetime.now(timezone.utc)
            db.commit()

    def load_relevant_memory(
        self,
        officer_id: str,
        team: str = "Claims Team",
        query_text: str = "",
        task_id: int | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        with self._session_factory() as db:
            token = self._get_agent_token(db, "Claims Agent")
            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=token,
                tool_name="memory.search",
                params={
                    "owner_id": officer_id,
                    "team": team,
                    "query": query_text,
                    "limit": 10,
                    "task_id": task_id,
                    "thread_id": thread_id,
                    "node_name": "receive_claim",
                },
            )
            self._verify_result_hmac(db, res)
            items = (res.data or {}).get("items", []) if res.allowed else []
            return {"items": items, "audit_id": res.audit_id}

    def save_completion_memory(
        self,
        officer_id: str,
        task_id: int,
        claim_id: int | None,
        claim_status: str,
        provider_name: str = "",
        team: str = "Claims Team",
        thread_id: str | None = None,
    ) -> int | None:
        with self._session_factory() as db:
            token = self._get_agent_token(db, "Claims Agent")
            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=token,
                tool_name="memory.write",
                params={
                    "owner_id": officer_id,
                    "team": team,
                    "memory_key": f"claim_outcome_{claim_id or task_id}",
                    "memory_value": {
                        "claim_id": claim_id,
                        "final_status": claim_status,
                        "provider_name": provider_name,
                    },
                    "sensitivity": "internal",
                    "source_task_id": task_id,
                    "ttl_seconds": 86400 * 30,
                    "task_id": task_id,
                    "thread_id": thread_id,
                    "node_name": "complete_task",
                },
            )
            return res.audit_id
