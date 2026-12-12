from __future__ import annotations

from typing import Any, TypedDict
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents.claim_extractor import (
    extract_claim_data,
    extract_text_from_pdf_path,
)
from app.runner.gateway import ClaimsWorkflowGateway
from app.security.shield import security_shield


class ClaimState(TypedDict, total=False):
    """LangGraph state schema for the end-to-end Claims workflow."""

    task_id: int
    thread_id: str
    officer_id: str
    claim_id: int | None
    document_reference: str | None
    document_text: str
    extracted_claim_data: dict[str, Any]
    policy_result: dict[str, Any]
    kyc_result: dict[str, Any]
    fraud_result: dict[str, Any]
    shield_result: dict[str, Any]
    decision_draft: dict[str, Any]
    payment_request: dict[str, Any]
    approval_status: str
    execution_status: str
    claim_status: str
    errors: list[str]
    audit_event_ids: list[int]
    current_stage: str
    approval_id: int | None
    approved_by_user_id: int | None
    memory_context: list[dict[str, Any]]


def _append_audit(state: ClaimState, audit_id: int | None) -> list[int]:
    ids = list(state.get("audit_event_ids", []))
    if audit_id is not None and audit_id not in ids:
        ids.append(audit_id)
    return ids


def build_claims_graph(checkpointer, gateway: ClaimsWorkflowGateway):
    """Build and compile the 12-node Claims LangGraph StateGraph with conditional routing."""

    def receive_claim(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        gateway.update_task_stage(task_id, "receive_claim", status="running")
        claim_id = state.get("claim_id")
        loaded = gateway.load_claim_via_checkpoint(
            claim_id,
            task_id=task_id,
            thread_id=state["thread_id"],
        )
        claim_row = loaded.get("claim")
        errors = list(state.get("errors", []))
        audit_ids = _append_audit(state, loaded.get("audit_id"))

        doc_text = state.get("document_text", "")
        if not doc_text and state.get("document_reference"):
            doc_text = extract_text_from_pdf_path(state["document_reference"] or "")

        if not doc_text and claim_row is not None:
            doc_text = (
                f"Bank / Institution: {claim_row.get('provider_name')}\n"
                f"Reference / Loan No: {claim_row.get('invoice_number')}\n"
                f"Amount: {claim_row.get('claimed_amount')}\n"
                f"Date: {claim_row.get('incident_date')}\n"
                f"Facility / Policy ID: {claim_row.get('policy_id')}\n"
                f"Purpose / Details: {claim_row.get('description')}"
            )

        audit_id = gateway.record_audit(
            actor_id=state.get("officer_id", "system"),
            action="claims.receive_claim",
            resource_type="task",
            resource_id=str(task_id),
            decision="ALLOW",
            task_id=task_id,
            thread_id=state["thread_id"],
            agent_id="Claims Agent",
            node_name="receive_claim",
            event_type="node_execution",
            reason="Claim received and loaded via Checkpoint",
            input_summary={"claim_id": claim_id},
            output_summary={"has_claim_snapshot": claim_row is not None},
            details={"claim_id": claim_id, "document_reference": state.get("document_reference")},
        )
        audit_ids = _append_audit({"audit_event_ids": audit_ids}, audit_id)

        mem = gateway.load_relevant_memory(
            officer_id=state.get("officer_id", "claims.analyst"),
            query_text=str(claim_row.get("provider_name") or "") if claim_row else "",
            task_id=task_id,
            thread_id=state["thread_id"],
        )
        audit_ids = _append_audit({"audit_event_ids": audit_ids}, mem.get("audit_id"))

        return {
            "current_stage": "receive_claim",
            "execution_status": "running",
            "approval_status": state.get("approval_status", "not_required"),
            "document_text": doc_text,
            "policy_result": {"claim_snapshot": claim_row} if claim_row else state.get("policy_result", {}),
            "memory_context": mem.get("items", []),
            "errors": errors,
            "audit_event_ids": audit_ids,
        }

    def scan_document(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        gateway.update_task_stage(task_id, "scan_document")
        scan_dict = gateway.scan_claim_document(
            task_id=task_id,
            claim_id=state.get("claim_id"),
            document_reference=state.get("document_reference"),
            document_text=state.get("document_text", ""),
        )
        sanitized_text = scan_dict.pop("sanitized_text", state.get("document_text", ""))
        blocked = bool(scan_dict.get("blocked", False))
        audit_id = gateway.record_audit(
            actor_id="security_shield",
            action="shield.scan_document",
            resource_type="task",
            resource_id=str(task_id),
            decision="DENY" if blocked else "ALLOW",
            task_id=task_id,
            thread_id=state["thread_id"],
            agent_id="SecurityShield",
            node_name="scan_document",
            event_type="shield_detection" if blocked else "node_execution",
            reason="Document blocked by Security Shield" if blocked else "Document passed Security Shield scan",
            output_summary={"blocked": blocked, "risk_level": scan_dict.get("risk_level")},
            details=scan_dict,
        )
        errors = list(state.get("errors", []))
        if blocked:
            errors.extend(scan_dict.get("findings", []))
        return {
            "current_stage": "scan_document",
            "document_text": sanitized_text,
            "shield_result": scan_dict,
            "errors": errors,
            "audit_event_ids": _append_audit(state, audit_id),
        }

    def extract_claim(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        gateway.update_task_stage(task_id, "extract_claim")
        claim_snapshot = (state.get("policy_result") or {}).get("claim_snapshot") or {}
        extracted = extract_claim_data(
            text=state.get("document_text", ""),
            fallback=claim_snapshot,
        )
        audit_id = gateway.record_audit(
            actor_id="Claims Agent",
            action="claims.extract_claim",
            resource_type="claim",
            resource_id=str(state.get("claim_id") or task_id),
            decision="ALLOW",
            task_id=task_id,
            thread_id=state["thread_id"],
            agent_id="Claims Agent",
            node_name="extract_claim",
            event_type="node_execution",
            reason=f"Extracted claim fields via {extracted.extraction_source}",
            output_summary={"bill_number": extracted.bill_number, "amount": extracted.amount},
            details={"extraction_source": extracted.extraction_source, "amount": extracted.amount},
        )
        return {
            "current_stage": "extract_claim",
            "extracted_claim_data": extracted.model_dump(),
            "audit_event_ids": _append_audit(state, audit_id),
        }

    def check_policy(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        gateway.update_task_stage(task_id, "check_policy")
        extracted = state.get("extracted_claim_data") or {}
        snapshot = (state.get("policy_result") or {}).get("claim_snapshot") or {}
        policy_id = snapshot.get("policy_id") or extracted.get("policy_id")
        amount = float(extracted.get("amount") or snapshot.get("claimed_amount") or 0.0)
        claim_type = snapshot.get("claim_type")

        result = gateway.check_policy_via_checkpoint(
            policy_id=policy_id,
            claimed_amount=amount,
            claim_type=claim_type,
            task_id=task_id,
            thread_id=state["thread_id"],
        )
        result["claim_snapshot"] = snapshot
        errors = list(state.get("errors", []))
        if not result.get("valid"):
            errors.append(str(result.get("reason", "Policy validation failed")))
        return {
            "current_stage": "check_policy",
            "policy_result": result,
            "errors": errors,
            "audit_event_ids": _append_audit(state, result.get("audit_id")),
        }

    def call_kyc(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        gateway.update_task_stage(task_id, "call_kyc")
        snapshot = (state.get("policy_result") or {}).get("claim_snapshot") or {}
        customer_id = snapshot.get("customer_id")
        if customer_id is None and (state.get("policy_result") or {}).get("policy"):
            customer_id = state["policy_result"]["policy"].get("customer_id")

        kyc_res = gateway.run_kyc_via_checkpoint(
            customer_id,
            parent_thread_id=state.get("thread_id"),
            task_id=task_id,
        )
        audit_ids = list(state.get("audit_event_ids", []))
        for aid in kyc_res.get("audit_ids", []):
            audit_ids = _append_audit({"audit_event_ids": audit_ids}, aid)

        return {
            "current_stage": "call_kyc",
            "kyc_result": kyc_res,
            "audit_event_ids": audit_ids,
        }

    def call_fraud(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        gateway.update_task_stage(task_id, "call_fraud")
        snapshot = (state.get("policy_result") or {}).get("claim_snapshot") or {}
        extracted = state.get("extracted_claim_data") or {}
        claim_summary = {
            "claim_id": state.get("claim_id"),
            "claim_number": snapshot.get("claim_number", ""),
            "policy_id": snapshot.get("policy_id") or extracted.get("policy_id"),
            "claim_type": snapshot.get("claim_type", ""),
            "claimed_amount": float(extracted.get("amount") or snapshot.get("claimed_amount") or 0.0),
            "invoice_number": snapshot.get("invoice_number") or extracted.get("bill_number", ""),
            "provider_name": snapshot.get("provider_name") or extracted.get("hospital", ""),
            "incident_date": str(snapshot.get("incident_date") or extracted.get("date", "")),
        }
        fraud_res = gateway.run_fraud_via_checkpoint(
            state.get("claim_id"),
            claim_summary=claim_summary,
            parent_thread_id=state.get("thread_id"),
            task_id=task_id,
        )
        audit_ids = list(state.get("audit_event_ids", []))
        for aid in fraud_res.get("audit_ids", []):
            audit_ids = _append_audit({"audit_event_ids": audit_ids}, aid)
        return {
            "current_stage": "call_fraud",
            "fraud_result": fraud_res,
            "audit_event_ids": audit_ids,
        }

    def draft_decision(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        gateway.update_task_stage(task_id, "draft_decision")

        policy_res = state.get("policy_result") or {}
        kyc_res = state.get("kyc_result") or {}
        fraud_res = state.get("fraud_result") or {}
        extracted = state.get("extracted_claim_data") or {}
        payable = float(policy_res.get("payable_amount") or extracted.get("amount") or 0.0)

        reasons: list[str] = []
        if not policy_res.get("valid", False):
            reason_code = policy_res.get("reason_code")
            reasons.append(str(policy_res.get("reason", "Invalid policy")))
            if reason_code in {"expired_or_inactive", "policy_not_found"}:
                outcome = "reject"
                payable = 0.0
            else:
                outcome = "needs_human_review"
        elif kyc_res.get("high_risk", False):
            reasons.append(str(kyc_res.get("reason", "High-risk KYC requires review")))
            outcome = "needs_human_review"
        elif fraud_res.get("fraud_alert", False):
            reasons.append(
                f"Fraud alert raised (score={fraud_res.get('fraud_score')}, signals={fraud_res.get('signals')})"
            )
            outcome = "needs_human_review"
        else:
            reasons.append("Policy, KYC, and Fraud checks passed.")
            outcome = "approve_for_payment"

        draft = {
            "outcome": outcome,
            "payable_amount": payable,
            "reasons": reasons,
        }
        audit_id = gateway.record_audit(
            actor_id="Claims Agent",
            action="claims.draft_decision",
            resource_type="claim",
            resource_id=str(state.get("claim_id") or task_id),
            decision="ALLOW" if outcome != "reject" else "DENY",
            task_id=task_id,
            thread_id=state["thread_id"],
            agent_id="Claims Agent",
            node_name="draft_decision",
            event_type="node_execution",
            reason="; ".join(reasons),
            output_summary=draft,
            details=draft,
        )
        return {
            "current_stage": "draft_decision",
            "decision_draft": draft,
            "audit_event_ids": _append_audit(state, audit_id),
        }

    def request_payment(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        gateway.update_task_stage(task_id, "request_payment")
        draft = state.get("decision_draft") or {}
        policy_res = state.get("policy_result") or {}
        fraud_res = state.get("fraud_result") or {}
        snapshot = policy_res.get("claim_snapshot") or {}
        policy_obj = policy_res.get("policy") or {}

        policy_id = policy_obj.get("id") or snapshot.get("policy_id")
        amount = float(draft.get("payable_amount") or 0.0)
        force_review = draft.get("outcome") == "needs_human_review"

        gate = gateway.evaluate_payment_gate(
            claim_id=state.get("claim_id"),
            policy_id=int(policy_id) if policy_id is not None else None,
            amount=amount,
            fraud_alert=bool(fraud_res.get("fraud_alert", False)),
            force_human_review=force_review,
            task_id=task_id,
            thread_id=state["thread_id"],
        )
        return {
            "current_stage": "request_payment",
            "payment_request": gate,
            "approval_status": "pending" if gate["decision"] == "NEEDS_APPROVAL" else state.get("approval_status", "not_required"),
            "audit_event_ids": _append_audit(state, gate.get("audit_id")),
        }

    def approval_interrupt(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        thread_id = state["thread_id"]
        payment_req = state.get("payment_request") or {}
        amount = float(payment_req.get("amount") or 0.0)
        reason = str(payment_req.get("reason") or "Human approval required by policy.")

        approval_id = gateway.ensure_pending_approval(
            task_id=task_id,
            thread_id=thread_id,
            requested_amount=amount,
            reason=reason,
        )

        human_response = interrupt(
            {
                "approval_id": approval_id,
                "task_id": task_id,
                "thread_id": thread_id,
                "claim_id": state.get("claim_id"),
                "amount": amount,
                "reason": reason,
            }
        )

        decision = str((human_response or {}).get("decision", "rejected")).lower()
        reviewer_id = (human_response or {}).get("reviewer_id")
        officer_username = str((human_response or {}).get("officer_id") or f"user:{reviewer_id or 'reviewer'}")
        normalized_decision = (
            "approved"
            if decision == "approved"
            else ("cancelled" if decision == "cancelled" else "rejected")
        )
        audit_id = gateway.record_audit(
            actor_id=officer_username,
            action=f"approval.{normalized_decision}",
            resource_type="approval",
            resource_id=str(approval_id),
            decision="ALLOW" if normalized_decision == "approved" else "DENY",
            task_id=task_id,
            thread_id=thread_id,
            agent_id=officer_username,
            node_name="approval_interrupt",
            event_type="approval_decision",
            reason=f"Officer {officer_username} {normalized_decision} approval #{approval_id}",
            output_summary={"approval_status": normalized_decision},
            details={"task_id": task_id, "thread_id": thread_id, "note": (human_response or {}).get("note")},
        )
        return {
            "current_stage": "approval_interrupt",
            "approval_id": approval_id,
            "approval_status": normalized_decision,
            "approved_by_user_id": reviewer_id,
            "execution_status": "running",
            "audit_event_ids": _append_audit(state, audit_id),
        }

    def execute_simulated_payment(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        gateway.update_task_stage(task_id, "execute_simulated_payment", status="running")
        payment_req = dict(state.get("payment_request") or {})
        claim_id = state.get("claim_id")
        policy_id = payment_req.get("policy_id")
        amount = float(payment_req.get("amount") or 0.0)

        if claim_id is None or policy_id is None:
            errors = list(state.get("errors", []))
            errors.append("Cannot execute simulated payment without claim_id and policy_id.")
            return {
                "current_stage": "execute_simulated_payment",
                "execution_status": "failed",
                "errors": errors,
            }

        tx_result = gateway.execute_payment_via_checkpoint(
            claim_id=int(claim_id),
            policy_id=int(policy_id),
            amount=amount,
            thread_id=state["thread_id"],
            approval_id=state.get("approval_id"),
            approved_by_user_id=state.get("approved_by_user_id"),
            task_id=task_id,
        )
        payment_req.update(tx_result)
        errors = list(state.get("errors", []))
        if not tx_result.get("executed"):
            errors.append(str(tx_result.get("reason", "Payment blocked by Checkpoint")))

        return {
            "current_stage": "execute_simulated_payment",
            "payment_request": payment_req,
            "errors": errors,
            "audit_event_ids": _append_audit(state, tx_result.get("audit_id")),
        }

    def complete_task(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        payment_req = state.get("payment_request") or {}
        executed = bool(payment_req.get("executed", False))
        approval_status = state.get("approval_status", "not_required")
        draft_outcome = (state.get("decision_draft") or {}).get("outcome")

        if executed:
            claim_status = "paid"
            approved_amount = float(payment_req.get("amount") or 0.0)
            final_task_status = "completed"
        elif approval_status == "cancelled":
            claim_status = "cancelled"
            approved_amount = 0.0
            final_task_status = "cancelled"
        elif approval_status == "rejected" or draft_outcome == "reject" or payment_req.get("decision") == "DENY":
            claim_status = "rejected"
            approved_amount = 0.0
            final_task_status = "completed"
        else:
            claim_status = "reviewed"
            approved_amount = None
            final_task_status = "completed"

        audit_id = gateway.record_audit(
            actor_id="claims_workflow",
            action="claims.complete_task",
            resource_type="task",
            resource_id=str(task_id),
            decision="ALLOW",
            task_id=task_id,
            thread_id=state["thread_id"],
            agent_id="Claims Agent",
            node_name="complete_task",
            event_type="graph_completion",
            reason=f"Claims workflow completed with claim_status={claim_status}",
            output_summary={"claim_status": claim_status, "executed_payment": executed, "task_status": final_task_status},
            details={"claim_status": claim_status, "executed_payment": executed, "task_status": final_task_status},
        )
        audit_ids = _append_audit(state, audit_id)

        result_payload = {
            "extracted_claim_data": state.get("extracted_claim_data"),
            "policy_result": state.get("policy_result"),
            "kyc_result": state.get("kyc_result"),
            "fraud_result": state.get("fraud_result"),
            "shield_result": state.get("shield_result"),
            "decision_draft": state.get("decision_draft"),
            "payment_request": payment_req,
            "approval_status": approval_status,
            "claim_status": claim_status,
            "errors": state.get("errors", []),
            "audit_event_ids": audit_ids,
        }
        snapshot = (state.get("policy_result") or {}).get("claim_snapshot") or {}
        mem_audit_id = gateway.save_completion_memory(
            officer_id=state.get("officer_id", "claims.analyst"),
            task_id=task_id,
            claim_id=state.get("claim_id"),
            claim_status=claim_status,
            provider_name=str(snapshot.get("provider_name") or ""),
            thread_id=state["thread_id"],
        )
        audit_ids = _append_audit({"audit_event_ids": audit_ids}, mem_audit_id)

        gateway.finalize_claim_and_task(
            task_id=task_id,
            claim_id=state.get("claim_id"),
            claim_status=claim_status,
            approved_amount=approved_amount,
            task_status=final_task_status,
            current_node="complete_task",
            result_payload=result_payload,
        )
        return {
            "current_stage": "complete_task",
            "execution_status": final_task_status,
            "claim_status": claim_status,
            "audit_event_ids": audit_ids,
        }

    def quarantine_task(state: ClaimState) -> ClaimState:
        task_id = state["task_id"]
        shield_res = state.get("shield_result") or {}
        audit_id = gateway.record_audit(
            actor_id="security_shield",
            action="claims.quarantine_task",
            resource_type="task",
            resource_id=str(task_id),
            decision="DENY",
            task_id=task_id,
            thread_id=state["thread_id"],
            agent_id="SecurityShield",
            node_name="quarantine_task",
            event_type="graph_completion",
            reason="Claims workflow quarantined due to Security Shield findings",
            output_summary={"task_status": "quarantined", "findings": shield_res.get("findings", [])},
            details={"findings": shield_res.get("findings", [])},
        )
        audit_ids = _append_audit(state, audit_id)
        result_payload = {
            "shield_result": shield_res,
            "errors": state.get("errors", []),
            "audit_event_ids": audit_ids,
        }
        gateway.finalize_claim_and_task(
            task_id=task_id,
            claim_id=state.get("claim_id"),
            claim_status="quarantined",
            approved_amount=0.0,
            task_status="quarantined",
            current_node="quarantine_task",
            result_payload=result_payload,
        )
        return {
            "current_stage": "quarantine_task",
            "execution_status": "quarantined",
            "audit_event_ids": audit_ids,
        }

    # --- Conditional Routers ---
    def route_after_shield(state: ClaimState) -> str:
        if (state.get("shield_result") or {}).get("blocked"):
            return "quarantine"
        return "extract"

    def route_after_policy(state: ClaimState) -> str:
        if not (state.get("policy_result") or {}).get("valid", False):
            return "invalid_policy"
        return "valid_policy"

    def route_after_kyc(state: ClaimState) -> str:
        if (state.get("kyc_result") or {}).get("high_risk", False):
            return "high_risk"
        return "normal"

    def route_after_draft(state: ClaimState) -> str:
        if (state.get("decision_draft") or {}).get("outcome") == "reject":
            return "reject"
        return "request_payment"

    def route_after_payment_request(state: ClaimState) -> str:
        decision = (state.get("payment_request") or {}).get("decision", "DENY")
        if decision == "ALLOW":
            return "allow"
        if decision == "NEEDS_APPROVAL":
            return "needs_approval"
        return "deny"

    def route_after_approval(state: ClaimState) -> str:
        if state.get("approval_status") == "approved":
            return "approved"
        return "rejected"

    graph = StateGraph(ClaimState)
    graph.add_node("receive_claim", receive_claim)
    graph.add_node("scan_document", scan_document)
    graph.add_node("extract_claim", extract_claim)
    graph.add_node("check_policy", check_policy)
    graph.add_node("call_kyc", call_kyc)
    graph.add_node("call_fraud", call_fraud)
    graph.add_node("draft_decision", draft_decision)
    graph.add_node("request_payment", request_payment)
    graph.add_node("approval_interrupt", approval_interrupt)
    graph.add_node("execute_simulated_payment", execute_simulated_payment)
    graph.add_node("complete_task", complete_task)
    graph.add_node("quarantine_task", quarantine_task)

    graph.add_edge(START, "receive_claim")
    graph.add_edge("receive_claim", "scan_document")
    graph.add_conditional_edges(
        "scan_document",
        route_after_shield,
        {"quarantine": "quarantine_task", "extract": "extract_claim"},
    )
    graph.add_edge("extract_claim", "check_policy")
    graph.add_conditional_edges(
        "check_policy",
        route_after_policy,
        {"invalid_policy": "draft_decision", "valid_policy": "call_kyc"},
    )
    graph.add_conditional_edges(
        "call_kyc",
        route_after_kyc,
        {"high_risk": "draft_decision", "normal": "call_fraud"},
    )
    graph.add_edge("call_fraud", "draft_decision")
    graph.add_conditional_edges(
        "draft_decision",
        route_after_draft,
        {"reject": "complete_task", "request_payment": "request_payment"},
    )
    graph.add_conditional_edges(
        "request_payment",
        route_after_payment_request,
        {
            "allow": "execute_simulated_payment",
            "needs_approval": "approval_interrupt",
            "deny": "complete_task",
        },
    )
    graph.add_conditional_edges(
        "approval_interrupt",
        route_after_approval,
        {"approved": "execute_simulated_payment", "rejected": "complete_task"},
    )
    graph.add_edge("execute_simulated_payment", "complete_task")
    graph.add_edge("complete_task", END)
    graph.add_edge("quarantine_task", END)

    return graph.compile(checkpointer=checkpointer)
