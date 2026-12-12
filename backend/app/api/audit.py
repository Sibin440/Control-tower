from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.audit.recorder import verify_audit_chain
from app.database.session import get_db
from app.models.governance import AuditLog, SecurityEvent
from app.models.workflow import Approval, ApprovalHistory, PaymentTransaction, Task
from app.schemas.checkpoint import AuditChainVerifyResponse, AuditLogRead
from app.schemas.claims import ApprovalHistoryRead, ApprovalRead, TaskRead

router = APIRouter(prefix="/api/audit", tags=["black-box-audit"])


@router.get("/events", response_model=list[AuditLogRead])
def list_audit_events(
    task_id: int | None = Query(default=None),
    thread_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    decision: str | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[AuditLogRead]:
    """Query tamper-evident Black Box audit events with optional filtering."""
    query = db.query(AuditLog)
    if task_id is not None:
        query = query.filter(AuditLog.task_id == task_id)
    if thread_id:
        query = query.filter(AuditLog.thread_id == thread_id)
    if event_type:
        query = query.filter(AuditLog.event_type == event_type)
    if decision:
        query = query.filter(AuditLog.decision == decision)
    if agent_id:
        query = query.filter(AuditLog.agent_id == agent_id)
    return (
        query.order_by(AuditLog.sequence_no.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get("/logs", response_model=list[AuditLogRead])
def list_audit_logs_compat(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[AuditLogRead]:
    """Backwards-compatible alias for listing recent Black Box audit logs."""
    return (
        db.query(AuditLog)
        .order_by(AuditLog.sequence_no.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get("/verify", response_model=AuditChainVerifyResponse)
def verify_chain_endpoint(db: Session = Depends(get_db)) -> AuditChainVerifyResponse:
    """Verify SHA-256 hash chain integrity across all Black Box audit records."""
    res = verify_audit_chain(db)
    return AuditChainVerifyResponse(
        valid=res.valid,
        records_checked=res.records_checked,
        broken_sequence_no=res.broken_sequence_no,
        tamper_type=res.tamper_type,
        failure_reason=res.failure_reason,
    )


@router.get("/replay/{thread_id}")
def replay_workflow_timeline(
    thread_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Read-only Black Box Replay for a workflow thread.
    Reconstructs timeline, Checkpoint decisions, approvals, Shield alerts, and final outcome
    strictly from persisted records WITHOUT re-executing any graph node, tool, or payment.
    """
    task = db.query(Task).filter(Task.thread_id == thread_id).first()
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow thread '{thread_id}' not found.",
        )

    events = (
        db.query(AuditLog)
        .filter(
            (AuditLog.thread_id == thread_id)
            | (AuditLog.thread_id.like(f"{thread_id}:%"))
            | (AuditLog.task_id == task.id)
        )
        .order_by(AuditLog.sequence_no.asc())
        .all()
    )
    approvals = (
        db.query(Approval)
        .filter(Approval.thread_id == thread_id)
        .order_by(Approval.id.asc())
        .all()
    )
    history = (
        db.query(ApprovalHistory)
        .filter(ApprovalHistory.thread_id == thread_id)
        .order_by(ApprovalHistory.id.asc())
        .all()
    )
    shield_alerts = (
        db.query(SecurityEvent)
        .filter(SecurityEvent.task_id == task.id)
        .order_by(SecurityEvent.id.asc())
        .all()
    )
    payments = (
        db.query(PaymentTransaction)
        .filter(PaymentTransaction.claim_id == task.claim_id)
        .all()
        if task.claim_id is not None
        else []
    )
    verification = verify_audit_chain(db)

    return {
        "thread_id": thread_id,
        "read_only_replay": True,
        "reexecuted_side_effects": False,
        "task": TaskRead.model_validate(task).model_dump(),
        "events": [AuditLogRead.model_validate(e).model_dump() for e in events],
        "approvals": [ApprovalRead.model_validate(a).model_dump() for a in approvals],
        "approval_history": [ApprovalHistoryRead.model_validate(h).model_dump() for h in history],
        "shield_alerts": [
            {
                "id": s.id,
                "event_type": s.event_type,
                "alert_type": s.alert_type,
                "severity": s.severity,
                "quarantine_status": s.quarantine_status,
                "detection_reasons": s.detection_reasons,
                "created_at": s.created_at.isoformat(),
            }
            for s in shield_alerts
        ],
        "payments": [
            {
                "tx_reference": p.tx_reference,
                "amount": p.amount,
                "currency": p.currency,
                "status": p.status,
                "is_simulated": p.is_simulated,
            }
            for p in payments
        ],
        "final_outcome": {
            "task_status": task.status,
            "current_node": task.current_node,
            "claim_status": (task.result or {}).get("claim_status"),
        },
        "chain_verification": {
            "valid": verification.valid,
            "records_checked": verification.records_checked,
            "tamper_type": verification.tamper_type,
            "failure_reason": verification.failure_reason,
        },
    }
