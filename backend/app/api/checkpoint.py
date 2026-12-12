from __future__ import annotations

from typing import Any
import yaml
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.audit.recorder import audit_recorder
from app.checkpoint.badges import (
    BadgeError,
    issue_badge,
    revoke_badge,
    verify_badge,
)
from app.checkpoint.operator_auth import OfficerAuthError, validate_human_approval_officer
from app.checkpoint.policy_engine import get_policy_engine
from app.checkpoint.service import checkpoint_service
from app.database.session import get_db
from app.schemas.checkpoint import (
    BadgeIssueRequest,
    BadgeIssueResponse,
    BadgeRevokeRequest,
    BadgeRevokeResponse,
    BadgeVerifyRequest,
    BadgeVerifyResponse,
    CheckpointExecuteRequest,
    CheckpointExecuteResponse,
    RegisteredToolRead,
)
from app.tools.registry import tool_registry

router = APIRouter(tags=["governance-checkpoint"])


@router.post("/api/badges/issue", response_model=BadgeIssueResponse, status_code=status.HTTP_201_CREATED)
def issue_agent_badge(
    payload: BadgeIssueRequest,
    db: Session = Depends(get_db),
) -> BadgeIssueResponse:
    try:
        issued = issue_badge(
            db=db,
            agent_id=payload.agent_id,
            expires_in_seconds=payload.expires_in_seconds,
            requested_scopes=payload.requested_scopes,
        )
        return BadgeIssueResponse(
            token=issued.token,
            token_id=issued.token_id,
            agent_id=issued.agent_id,
            agent_name=issued.agent_name,
            scopes=issued.scopes,
            issued_at=issued.issued_at,
            expires_at=issued.expires_at,
        )
    except BadgeError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/api/badges/verify", response_model=BadgeVerifyResponse)
def verify_agent_badge(
    payload: BadgeVerifyRequest,
    db: Session = Depends(get_db),
) -> BadgeVerifyResponse:
    try:
        verified = verify_badge(db, payload.token)
        return BadgeVerifyResponse(
            valid=True,
            token_id=verified.token_id,
            agent_id=verified.agent_id,
            agent_name=verified.agent_name,
            scopes=verified.scopes,
            issued_at=verified.issued_at,
            expires_at=verified.expires_at,
        )
    except BadgeError as exc:
        return BadgeVerifyResponse(valid=False, error=str(exc))


@router.post("/api/badges/revoke", response_model=BadgeRevokeResponse)
def revoke_agent_badge(
    payload: BadgeRevokeRequest,
    db: Session = Depends(get_db),
) -> BadgeRevokeResponse:
    record = revoke_badge(
        db=db,
        token_id=payload.token_id,
        subject=payload.subject,
        reason=payload.reason,
        revoked_by=payload.revoked_by,
    )
    return BadgeRevokeResponse(
        revoked=True,
        token_id=record.badge_jti,
        subject=record.subject,
        reason=record.reason,
        revoked_at=record.revoked_at,
    )


@router.post("/api/checkpoint/execute", response_model=CheckpointExecuteResponse)
def execute_via_checkpoint(
    payload: CheckpointExecuteRequest,
    db: Session = Depends(get_db),
) -> CheckpointExecuteResponse:
    result = checkpoint_service.authorize_and_execute(
        db=db,
        token=payload.token,
        tool_name=payload.tool_name,
        params=payload.params,
    )
    return CheckpointExecuteResponse(
        decision=result.decision,
        allowed=result.allowed,
        requires_approval=result.requires_approval,
        reason=result.reason,
        audit_id=result.audit_id,
        agent_id=result.agent_id,
        agent_name=result.agent_name,
        tool_name=result.tool_name,
        data=result.data,
        signature=result.signature.model_dump() if result.signature else None,
    )


@router.get("/api/checkpoint/tools", response_model=list[RegisteredToolRead])
def list_registered_tools() -> list[RegisteredToolRead]:
    return [
        RegisteredToolRead(
            name=tool.name,
            description=tool.description,
            required_scopes=tool.required_scopes,
        )
        for tool in tool_registry.list_tools()
    ]


@router.get("/api/checkpoint/policy")
def get_checkpoint_policy() -> dict[str, Any]:
    return get_policy_engine().raw_policy


class PolicyUpdateRequest(BaseModel):
    auto_approve_max_amount: float
    hard_max_amount: float
    payment_above_amount: float


@router.put("/api/checkpoint/policy")
def update_checkpoint_policy(
    payload: PolicyUpdateRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Admin-only endpoint to update deterministic policy thresholds in policy.yaml."""
    try:
        officer = validate_human_approval_officer(
            db=db,
            approval_id=0,
            action="policy.update",
            authorization_header=authorization,
        )
    except OfficerAuthError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    if officer.role != "admin":
        audit_recorder.record(
            db=db,
            actor_type="operator",
            actor_id=officer.username,
            action="policy.update",
            resource_type="policy",
            resource_id="policy.yaml",
            decision="DENY",
            event_type="checkpoint_decision",
            reason=f"Role '{officer.role}' is not authorized to edit policy.yaml (admin required).",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can modify Checkpoint policy thresholds.",
        )

    if payload.auto_approve_max_amount <= 0 or payload.hard_max_amount < payload.auto_approve_max_amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payment limit thresholds.",
        )

    engine = get_policy_engine()
    raw = dict(engine.raw_policy)
    raw.setdefault("payment_limits", {})
    raw["payment_limits"]["auto_approve_max_amount"] = float(payload.auto_approve_max_amount)
    raw["payment_limits"]["hard_max_amount"] = float(payload.hard_max_amount)
    raw.setdefault("human_approval_requirements", {})
    raw["human_approval_requirements"]["payment_above_amount"] = float(payload.payment_above_amount)

    with engine.policy_path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(raw, handle, sort_keys=False)
    engine.reload()

    audit_recorder.record(
        db=db,
        actor_type="operator",
        actor_id=officer.username,
        action="policy.update",
        resource_type="policy",
        resource_id="policy.yaml",
        decision="ALLOW",
        event_type="checkpoint_decision",
        reason="Administrator updated deterministic payment limits in policy.yaml",
        output_summary=raw["payment_limits"],
    )
    return engine.raw_policy
