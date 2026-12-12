from __future__ import annotations

from typing import Any
from sqlalchemy.orm import Session

from app.checkpoint.service import CheckpointResult, checkpoint_service
from app.models.governance import SecurityEvent
from app.security.hmac_signer import HmacVerificationError, verify_checkpoint_response


def checkpoint_node_execute(
    db: Session,
    state: dict[str, Any],
    tool_name: str,
    params: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], CheckpointResult]:
    """
    Reusable LangGraph node guard.
    Verifies Checkpoint HMAC response & replay protection before returning tool output to nodes.
    """
    token = str(state.get("badge_token", ""))
    result = checkpoint_service.authorize_and_execute(
        db=db,
        token=token,
        tool_name=tool_name,
        params=params or {},
    )

    if result.allowed and result.signature is not None:
        try:
            verify_checkpoint_response(
                db=db,
                tool_name=tool_name,
                decision=result.decision,
                data=result.data,
                envelope=result.signature,
            )
        except HmacVerificationError as exc:
            db.add(
                SecurityEvent(
                    event_type="hmac_violation",
                    alert_type="hmac_or_replay_rejected",
                    severity="critical",
                    source_name=f"checkpoint:{tool_name}",
                    document_status="rejected",
                    quarantine_status="none",
                    detection_reasons=[str(exc)],
                    blocked=True,
                )
            )
            db.commit()
            return (
                {
                    "checkpoint_decision": "DENY",
                    "checkpoint_audit_id": result.audit_id,
                    "checkpoint_reason": str(exc),
                    "approval_required": False,
                },
                CheckpointResult(
                    decision="DENY",
                    allowed=False,
                    requires_approval=False,
                    reason=str(exc),
                    audit_id=result.audit_id,
                    agent_id=result.agent_id,
                    agent_name=result.agent_name,
                    tool_name=tool_name,
                ),
            )

    state_update: dict[str, Any] = {
        "checkpoint_decision": result.decision,
        "checkpoint_audit_id": result.audit_id,
        "checkpoint_reason": result.reason,
        "approval_required": result.requires_approval,
    }
    if result.allowed and result.data is not None:
        state_update["tool_output"] = result.data
    return state_update, result


def checkpoint_route_decision(state: dict[str, Any]) -> str:
    """
    Deterministic LangGraph conditional edge router.
    Inspects only the Checkpoint-written `checkpoint_decision` field, never LLM text.
    """
    decision = state.get("checkpoint_decision")
    if decision == "ALLOW":
        return "allow"
    if decision == "NEEDS_APPROVAL":
        return "needs_approval"
    return "deny"
