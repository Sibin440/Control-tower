from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4
import jwt
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.audit.recorder import audit_recorder
from app.config.settings import get_settings
from app.models.agent import Agent
from app.models.user import User

AUTHORIZED_APPROVAL_ROLES = {
    "admin",
    "claims_approver",
    "fraud_reviewer",
    "compliance_officer",
    "loan_agent",
    "bank_manager",
}


class OfficerAuthError(PermissionError):
    """Raised when an actor is unauthorized to make a human approval decision."""


@dataclass(frozen=True)
class AuthenticatedOfficer:
    """Validated human officer identity authorized to act on approvals."""

    user_id: int
    username: str
    full_name: str
    role: str
    team: str


def issue_operator_token(
    db: Session,
    username: str,
    expires_in_seconds: int = 3600,
) -> dict:
    """Issue a human operator JWT (distinct from agent badges)."""
    user = db.query(User).filter(User.username == username, User.is_active.is_(True)).first()
    if user is None:
        raise OfficerAuthError(f"Operator '{username}' not found or inactive.")

    now_ts = int(datetime.now(timezone.utc).timestamp())
    exp_ts = now_ts + expires_in_seconds
    payload = {
        "iss": "claimguard-operator-auth",
        "sub": f"user:{user.id}",
        "actor_type": "human_operator",
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "team": user.team,
        "jti": f"opr-{uuid4().hex}",
        "iat": now_ts,
        "exp": exp_ts,
    }
    token = jwt.encode(payload, get_settings().jwt_secret, algorithm="HS256")
    return {
        "token": token,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "team": user.team,
        "can_approve": user.role in AUTHORIZED_APPROVAL_ROLES,
    }


def _reject_and_audit(
    db: Session,
    actor_id: str,
    action: str,
    resource_id: str,
    reason: str,
) -> None:
    audit_recorder.record(
        db=db,
        actor_type="operator_auth",
        actor_id=actor_id,
        action=action,
        resource_type="approval",
        resource_id=resource_id,
        decision="DENY",
        details={"reason": reason},
    )
    raise OfficerAuthError(reason)


def validate_human_approval_officer(
    db: Session,
    approval_id: int,
    action: str,
    authorization_header: str | None = None,
    reviewer_username: str | None = None,
) -> AuthenticatedOfficer:
    """
    Strictly verify that the caller is an active human officer with an authorized approval role.
    Never accepts an agent badge JWT, registered agent name, or LLM actor.
    """
    target_username = (reviewer_username or "").strip()

    if authorization_header and authorization_header.lower().startswith("bearer "):
        token = authorization_header.split(" ", 1)[1].strip()
        try:
            decoded = jwt.decode(
                token,
                get_settings().jwt_secret,
                algorithms=["HS256"],
            )
        except InvalidTokenError as exc:
            _reject_and_audit(
                db,
                actor_id="invalid_token",
                action=f"approval.{action}",
                resource_id=str(approval_id),
                reason=f"Invalid operator authorization token: {exc}",
            )
            raise  # unreachable

        # Explicitly reject agent badges or non-human tokens
        if decoded.get("agent_id") is not None or decoded.get("actor_type") != "human_operator":
            _reject_and_audit(
                db,
                actor_id=str(decoded.get("sub", "agent")),
                action=f"approval.{action}",
                resource_id=str(approval_id),
                reason="Agents and LLMs are strictly prohibited from approving or rejecting tasks.",
            )
        target_username = str(decoded.get("username") or "").strip()

    if not target_username:
        _reject_and_audit(
            db,
            actor_id="anonymous",
            action=f"approval.{action}",
            resource_id=str(approval_id),
            reason="Human officer identity is required for approval decisions.",
        )

    # Reject if username impersonates a registered AI agent or LLM
    lowered = target_username.lower()
    agent_names = {a.name.lower() for a in db.query(Agent).all()}
    if (
        lowered in agent_names
        or lowered.startswith("agent:")
        or lowered in {"llm", "gemini", "ai", "system", "bot"}
    ):
        _reject_and_audit(
            db,
            actor_id=target_username,
            action=f"approval.{action}",
            resource_id=str(approval_id),
            reason="Agents and LLMs cannot approve, reject, or cancel human approval tasks.",
        )

    user = db.query(User).filter(User.username == target_username).first()
    if user is None or not user.is_active:
        _reject_and_audit(
            db,
            actor_id=target_username,
            action=f"approval.{action}",
            resource_id=str(approval_id),
            reason=f"Officer '{target_username}' is unknown or inactive.",
        )

    if user.role not in AUTHORIZED_APPROVAL_ROLES:
        _reject_and_audit(
            db,
            actor_id=user.username,
            action=f"approval.{action}",
            resource_id=str(approval_id),
            reason=(
                f"Officer '{user.username}' with role '{user.role}' is not authorized "
                f"to decide approvals (requires one of {sorted(AUTHORIZED_APPROVAL_ROLES)})."
            ),
        )

    return AuthenticatedOfficer(
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        team=user.team,
    )


def validate_portal_actor(
    db: Session,
    resource_id: str,
    action: str,
    allowed_roles: set[str],
    authorization_header: str | None = None,
) -> AuthenticatedOfficer:
    """Validate an authenticated human portal actor against the required role set."""
    if not authorization_header or not authorization_header.lower().startswith("bearer "):
        _reject_and_audit(
            db,
            actor_id="anonymous",
            action=action,
            resource_id=resource_id,
            reason="Bearer authorization token is required.",
        )

    token = authorization_header.split(" ", 1)[1].strip()
    try:
        decoded = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=["HS256"],
        )
    except InvalidTokenError as exc:
        _reject_and_audit(
            db,
            actor_id="invalid_token",
            action=action,
            resource_id=resource_id,
            reason=f"Invalid authorization token: {exc}",
        )
        raise

    if decoded.get("agent_id") is not None or decoded.get("actor_type") != "human_operator":
        _reject_and_audit(
            db,
            actor_id=str(decoded.get("sub", "agent")),
            action=action,
            resource_id=resource_id,
            reason="Agents and LLMs cannot execute human portal decisions.",
        )

    username = str(decoded.get("username") or "").strip()
    user = db.query(User).filter(User.username == username, User.is_active.is_(True)).first()
    if user is None:
        _reject_and_audit(
            db,
            actor_id=username or "unknown",
            action=action,
            resource_id=resource_id,
            reason=f"User '{username}' not found or inactive.",
        )

    if user.role not in allowed_roles:
        _reject_and_audit(
            db,
            actor_id=user.username,
            action=action,
            resource_id=resource_id,
            reason=f"Role '{user.role}' is not permitted for '{action}' (requires {sorted(allowed_roles)}).",
        )

    return AuthenticatedOfficer(
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        team=user.team,
    )
