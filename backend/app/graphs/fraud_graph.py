from __future__ import annotations

from typing import Any, Callable, TypedDict
from langgraph.graph import END, START, StateGraph
from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from app.audit.recorder import audit_recorder
from app.checkpoint.badges import issue_badge
from app.checkpoint.service import checkpoint_service
from app.models.agent import Agent
from app.models.domain import Claim, Policy
from app.schemas.subgraphs import FraudClaimSummaryInput, FraudSubgraphOutput
from app.security.shield import security_shield


PII_FORBIDDEN_KEYS = {
    "full_name",
    "customer_name",
    "synthetic_aadhaar",
    "synthetic_pan",
    "aadhaar",
    "pan",
    "email",
    "phone",
    "address",
    "dob",
}


class FraudState(TypedDict, total=False):
    """LangGraph state schema for the isolated Fraud Check workflow."""

    task_id: int | None
    thread_id: str
    caller_agent: str
    claim_id: int
    claim_summary: dict[str, Any]
    badge_token: str
    input_valid: bool
    duplicate_bill_detected: bool
    repeated_claims_count: int
    amount_outlier: bool
    signals: list[str]
    reasons: list[str]
    fraud_score: float
    fraud_alert: bool
    alert_id: str | None
    fraud_summary: dict[str, Any]
    errors: list[str]
    audit_event_ids: list[int]
    current_stage: str


def build_fraud_graph(checkpointer, session_factory: Callable[[], Session]):
    """Build and compile the 7-node Fraud Check StateGraph."""

    def _record(
        action: str,
        resource_id: str,
        decision: str,
        details: dict[str, Any],
        state: FraudState | None = None,
        node_name: str | None = None,
    ) -> int:
        with session_factory() as db:
            return audit_recorder.record(
                db=db,
                actor_type="agent",
                actor_id="Fraud Check Agent",
                action=action,
                resource_type="fraud_subgraph",
                resource_id=resource_id,
                decision=decision,
                task_id=state.get("task_id") if state else None,
                thread_id=state.get("thread_id") if state else None,
                agent_id="Fraud Check Agent",
                node_name=node_name or action.split(".")[-1],
                event_type="node_execution",
                details=details,
            ).id

    def _get_fraud_badge(db: Session) -> str:
        agent = db.query(Agent).filter(Agent.name == "Fraud Check Agent").first()
        if agent is None or agent.status != "active":
            raise RuntimeError("Fraud Check Agent is disabled or missing.")
        return issue_badge(db, agent.id, expires_in_seconds=900).token

    def receive_claim_summary(state: FraudState) -> FraudState:
        raw_summary = dict(state.get("claim_summary") or {})
        # Strip any forbidden customer identity keys so Fraud Agent only receives summaries
        stripped_keys = [k for k in raw_summary if k in PII_FORBIDDEN_KEYS]
        sanitized = {k: v for k, v in raw_summary.items() if k not in PII_FORBIDDEN_KEYS}
        claim_id = int(sanitized.get("claim_id") or state["claim_id"])

        with session_factory() as db:
            token = _get_fraud_badge(db)
            if not sanitized.get("invoice_number") or sanitized.get("claimed_amount") is None:
                res = checkpoint_service.authorize_and_execute(
                    db=db,
                    token=token,
                    tool_name="claims.read",
                    params={
                        "claim_id": claim_id,
                        "task_id": state.get("task_id"),
                        "thread_id": state.get("thread_id"),
                        "node_name": "receive_claim_summary",
                    },
                )
                rows = (res.data or {}).get("claims", []) if res.allowed else []
                row = next((r for r in rows if r.get("id") == claim_id), None)
                if row:
                    sanitized = {
                        "claim_id": row["id"],
                        "claim_number": row.get("claim_number", ""),
                        "policy_id": row.get("policy_id"),
                        "claim_type": row.get("claim_type", ""),
                        "claimed_amount": float(row.get("claimed_amount") or 0.0),
                        "invoice_number": row.get("invoice_number", ""),
                        "provider_name": row.get("provider_name", ""),
                        "incident_date": str(row.get("incident_date", "")),
                    }
                audit_ids = list(state.get("audit_event_ids", [])) + [res.audit_id]
            else:
                audit_ids = list(state.get("audit_event_ids", []))

        aid = _record(
            "fraud.receive_claim_summary",
            str(claim_id),
            "ALLOW",
            {"stripped_pii_keys": stripped_keys},
            state=state,
        )
        audit_ids.append(aid)
        return {
            "current_stage": "receive_claim_summary",
            "claim_id": claim_id,
            "claim_summary": sanitized,
            "badge_token": token,
            "signals": [],
            "reasons": [],
            "errors": list(state.get("errors", [])),
            "audit_event_ids": audit_ids,
        }

    def validate_input(state: FraudState) -> FraudState:
        summary = state.get("claim_summary") or {}
        errors = list(state.get("errors", []))
        try:
            validated = FraudClaimSummaryInput.model_validate(
                {"claim_id": state["claim_id"], **summary}
            )
            valid = True
            clean_summary = validated.model_dump()
        except Exception as exc:
            valid = False
            clean_summary = summary
            errors.append(f"Invalid fraud summary input: {exc}")

        aid = _record(
            "fraud.validate_input",
            str(state["claim_id"]),
            "ALLOW" if valid else "DENY",
            {"input_valid": valid},
            state=state,
        )
        return {
            "current_stage": "validate_input",
            "claim_summary": clean_summary,
            "input_valid": valid,
            "errors": errors,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [aid],
        }

    def check_duplicate_bill(state: FraudState) -> FraudState:
        summary = state.get("claim_summary") or {}
        claim_id = state["claim_id"]
        invoice_no = str(summary.get("invoice_number") or "")
        signals = list(state.get("signals", []))
        reasons = list(state.get("reasons", []))
        dup_detected = False

        with session_factory() as db:
            # Verify through Checkpoint claims.read (returns summary-only masked rows)
            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=state["badge_token"],
                tool_name="claims.read",
                params={
                    "claim_id": claim_id,
                    "task_id": state.get("task_id"),
                    "thread_id": state.get("thread_id"),
                    "node_name": "check_duplicate_bill",
                },
            )
            matching_db = 0
            if invoice_no:
                matching_db = (
                    db.query(Claim)
                    .filter(Claim.invoice_number == invoice_no, Claim.id != claim_id)
                    .count()
                )
            target_row = db.query(Claim).filter(Claim.id == claim_id).first()
            if matching_db > 0 or (target_row is not None and target_row.is_duplicate):
                dup_detected = True
                signals.append("duplicate_bill")
                reasons.append(
                    f"Invoice '{invoice_no}' matches another synthetic claim record."
                )

        return {
            "current_stage": "check_duplicate_bill",
            "duplicate_bill_detected": dup_detected,
            "signals": signals,
            "reasons": reasons,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [res.audit_id],
        }

    def check_repeated_claims(state: FraudState) -> FraudState:
        summary = state.get("claim_summary") or {}
        claim_id = state["claim_id"]
        provider = str(summary.get("provider_name") or "")
        amount = float(summary.get("claimed_amount") or 0.0)
        signals = list(state.get("signals", []))
        reasons = list(state.get("reasons", []))
        repeated_count = 0

        with session_factory() as db:
            # Use Checkpoint fraud.check tool
            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=state["badge_token"],
                tool_name="fraud.check",
                params={
                    "claim_id": claim_id,
                    "task_id": state.get("task_id"),
                    "thread_id": state.get("thread_id"),
                    "node_name": "check_repeated_claims",
                },
            )
            tool_signals = (res.data or {}).get("signals", []) if res.allowed else []
            if "repeated_similar_claim" in tool_signals:
                repeated_count += 1

            # Also check provider + amount clustering on claim summaries (no PII read)
            candidates = (
                db.query(Claim)
                .filter(Claim.id != claim_id, Claim.claimed_amount == amount)
                .limit(20)
                .all()
            )
            for cand in candidates:
                if provider and fuzz.ratio(provider, cand.provider_name) >= 90:
                    repeated_count += 1

            if repeated_count > 0:
                signals.append("repeated_claims")
                reasons.append(
                    f"Detected {repeated_count} repeated claim(s) with identical amount and provider."
                )

        return {
            "current_stage": "check_repeated_claims",
            "repeated_claims_count": repeated_count,
            "signals": signals,
            "reasons": reasons,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [res.audit_id],
        }

    def check_amount_outlier(state: FraudState) -> FraudState:
        summary = state.get("claim_summary") or {}
        claim_id = state["claim_id"]
        amount = float(summary.get("claimed_amount") or 0.0)
        policy_id = summary.get("policy_id")
        signals = list(state.get("signals", []))
        reasons = list(state.get("reasons", []))
        outlier = False

        with session_factory() as db:
            target = db.query(Claim).filter(Claim.id == claim_id).first()
            pol = (
                db.query(Policy).filter(Policy.id == int(policy_id)).first()
                if policy_id
                else None
            )
            if pol is not None and amount >= pol.coverage_limit * 0.85:
                outlier = True
                signals.append("amount_outlier")
                reasons.append(
                    f"Claimed amount {amount:.2f} is >= 85% of policy coverage limit {pol.coverage_limit:.2f}."
                )
            elif amount >= 200000.0:
                outlier = True
                signals.append("amount_outlier")
                reasons.append(f"Claimed amount {amount:.2f} exceeds statistical threshold 200000.00.")

            base_score = float(target.fraud_score) if target is not None else 0.05
            computed_score = base_score
            if state.get("duplicate_bill_detected"):
                computed_score = max(computed_score, 0.88)
            if state.get("repeated_claims_count", 0) > 0:
                computed_score = max(computed_score, 0.76)
            if outlier:
                computed_score = max(computed_score, 0.78)
            if target is not None and target.fraud_flag:
                computed_score = max(computed_score, 0.75)

            fraud_alert = bool(signals) or computed_score >= 0.65

        aid = _record(
            "fraud.check_amount_outlier",
            str(claim_id),
            "ALLOW",
            {
                "amount_outlier": outlier,
                "fraud_score": round(computed_score, 3),
                "fraud_alert": fraud_alert,
            },
            state=state,
        )
        return {
            "current_stage": "check_amount_outlier",
            "amount_outlier": outlier,
            "fraud_score": round(computed_score, 3),
            "fraud_alert": fraud_alert,
            "signals": signals,
            "reasons": reasons,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [aid],
        }

    def create_alert(state: FraudState) -> FraudState:
        claim_id = state["claim_id"]
        score = float(state.get("fraud_score", 0.0))
        reasons = state.get("reasons") or ["Elevated deterministic fraud risk score"]
        with session_factory() as db:
            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=state["badge_token"],
                tool_name="alerts.create",
                params={
                    "claim_id": claim_id,
                    "severity": "high" if score >= 0.8 else "medium",
                    "reason": "; ".join(reasons),
                    "task_id": state.get("task_id"),
                    "thread_id": state.get("thread_id"),
                    "node_name": "create_alert",
                },
            )
            alert_id = (res.data or {}).get("alert_id") if res.allowed else None
        return {
            "current_stage": "create_alert",
            "alert_id": alert_id,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [res.audit_id],
        }

    def generate_fraud_summary(state: FraudState) -> FraudState:
        score = float(state.get("fraud_score", 0.0))
        alert = bool(state.get("fraud_alert", False))
        signals = list(dict.fromkeys(state.get("signals", [])))
        reasons = list(state.get("reasons", []))
        if not reasons:
            reasons = ["No duplicate bill, repeated claim, or amount outlier signals detected."]

        risk_level = (
            "critical"
            if score >= 0.85
            else ("high" if score >= 0.65 else ("medium" if score >= 0.35 else "low"))
        )
        explanation = (
            f"Fraud screening {'flagged' if alert else 'cleared'} claim #{state['claim_id']} "
            f"with score {score:.2f} ({risk_level} risk). Signals: {', '.join(signals) if signals else 'none'}."
        )
        with session_factory() as db:
            shield_check = security_shield.scan_document(
                explanation,
                source_name="fraud_summary",
                db=db,
            )

        summary_model = FraudSubgraphOutput(
            claim_id=state["claim_id"],
            fraud_alert=alert,
            fraud_score=score,
            risk_level=risk_level,
            signals=signals,
            duplicate_bill_detected=bool(state.get("duplicate_bill_detected", False)),
            repeated_claims_count=int(state.get("repeated_claims_count", 0)),
            amount_outlier=bool(state.get("amount_outlier", False)),
            alert_id=state.get("alert_id"),
            reasons=reasons,
            explanation=shield_check.sanitized_text,
            shield_validated=shield_check.safe,
            audit_event_ids=list(state.get("audit_event_ids", [])),
        )
        aid = _record(
            "fraud.generate_fraud_summary",
            str(state["claim_id"]),
            "ALLOW" if shield_check.safe else "DENY",
            {"fraud_alert": alert, "risk_level": risk_level, "signals": signals},
            state=state,
        )
        summary_dict = summary_model.model_dump()
        summary_dict["audit_event_ids"].append(aid)

        return {
            "current_stage": "generate_fraud_summary",
            "fraud_summary": summary_dict,
            "audit_event_ids": summary_dict["audit_event_ids"],
        }

    def route_after_outlier(state: FraudState) -> str:
        return "create_alert" if state.get("fraud_alert") else "summarize"

    graph = StateGraph(FraudState)
    graph.add_node("receive_claim_summary", receive_claim_summary)
    graph.add_node("validate_input", validate_input)
    graph.add_node("check_duplicate_bill", check_duplicate_bill)
    graph.add_node("check_repeated_claims", check_repeated_claims)
    graph.add_node("check_amount_outlier", check_amount_outlier)
    graph.add_node("create_alert", create_alert)
    graph.add_node("generate_fraud_summary", generate_fraud_summary)

    graph.add_edge(START, "receive_claim_summary")
    graph.add_edge("receive_claim_summary", "validate_input")
    graph.add_edge("validate_input", "check_duplicate_bill")
    graph.add_edge("check_duplicate_bill", "check_repeated_claims")
    graph.add_edge("check_repeated_claims", "check_amount_outlier")
    graph.add_conditional_edges(
        "check_amount_outlier",
        route_after_outlier,
        {
            "create_alert": "create_alert",
            "summarize": "generate_fraud_summary",
        },
    )
    graph.add_edge("create_alert", "generate_fraud_summary")
    graph.add_edge("generate_fraud_summary", END)

    return graph.compile(checkpointer=checkpointer)
