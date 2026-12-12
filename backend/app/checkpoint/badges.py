from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4
import jwt
from jwt import ExpiredSignatureError, InvalidTokenError
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.models.agent import Agent
from app.models.user import RevokedBadge


class BadgeError(ValueError):
    """Base error for agent JWT badge validation failures."""


class BadgeMalformedError(BadgeError):
    """Raised when a badge token cannot be decoded or lacks required claims."""


class BadgeExpiredError(BadgeError):
    """Raised when a badge token has expired."""


class BadgeRevokedError(BadgeError):
    """Raised when a badge token ID has been revoked."""


class BadgeUnauthorizedError(BadgeError):
    """Raised when an agent is missing, disabled, or scopes are unauthorized."""


@dataclass(frozen=True)
class IssuedBadge:
    """Issued JWT badge payload and metadata."""

    token: str
    token_id: str
    agent_id: int
    agent_name: str
    scopes: list[str]
    issued_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class VerifiedBadge:
    """Verified agent identity extracted from a validated JWT badge."""

    token_id: str
    agent_id: int
    agent_name: str
    scopes: list[str]
    issued_at: datetime
    expires_at: datetime


def issue_badge(
    db: Session,
    agent_id: int,
    expires_in_seconds: int = 900,
    requested_scopes: list[str] | None = None,
) -> IssuedBadge:
    """Issue a unique, least-privilege JWT badge for an active registered agent."""
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if agent is None:
        raise BadgeUnauthorizedError(f"Agent id={agent_id} does not exist.")
    if agent.status != "active":
        raise BadgeUnauthorizedError(
            f"Agent '{agent.name}' is disabled and cannot receive a badge."
        )
    if expires_in_seconds <= 0:
        raise BadgeError("expires_in_seconds must be positive.")

    registered_scopes = list(agent.scopes or [])
    if requested_scopes is not None:
        unauthorized = [s for s in requested_scopes if s not in registered_scopes]
        if unauthorized:
            raise BadgeUnauthorizedError(
                f"Agent '{agent.name}' is not permitted scopes: {unauthorized}"
            )
        granted_scopes = list(dict.fromkeys(requested_scopes))
    else:
        granted_scopes = registered_scopes

    now = datetime.now(timezone.utc)
    now_ts = int(now.timestamp())
    exp_ts = now_ts + int(expires_in_seconds)
    exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc)
    token_id = f"bdg-{uuid4().hex}"

    payload = {
        "iss": "claimguard-checkpoint",
        "sub": f"agent:{agent.id}",
        "agent_id": agent.id,
        "agent_name": agent.name,
        "scopes": granted_scopes,
        "token_id": token_id,
        "jti": token_id,
        "issued_at": now_ts,
        "iat": now_ts,
        "expires_at": exp_ts,
        "exp": exp_ts,
    }

    secret = get_settings().jwt_secret
    token = jwt.encode(payload, secret, algorithm="HS256")
    return IssuedBadge(
        token=token,
        token_id=token_id,
        agent_id=agent.id,
        agent_name=agent.name,
        scopes=granted_scopes,
        issued_at=datetime.fromtimestamp(now_ts, tz=timezone.utc),
        expires_at=exp_dt,
    )


def verify_badge(db: Session, token: str) -> VerifiedBadge:
    """Decode and strictly verify a JWT badge against signature, expiry, revocation, and agent status."""
    if not token or not isinstance(token, str):
        raise BadgeMalformedError("Badge token is missing.")

    secret = get_settings().jwt_secret
    try:
        decoded = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"require": ["agent_id", "scopes", "token_id", "issued_at", "expires_at", "exp"]},
        )
    except ExpiredSignatureError as exc:
        raise BadgeExpiredError("Agent badge has expired.") from exc
    except InvalidTokenError as exc:
        raise BadgeMalformedError(f"Malformed or invalid badge token: {exc}") from exc

    agent_id = decoded.get("agent_id")
    scopes = decoded.get("scopes")
    token_id = decoded.get("token_id")
    issued_at_ts = decoded.get("issued_at")
    expires_at_ts = decoded.get("expires_at")

    if (
        not isinstance(agent_id, int)
        or not isinstance(scopes, list)
        or not isinstance(token_id, str)
        or not token_id
        or not isinstance(issued_at_ts, (int, float))
        or not isinstance(expires_at_ts, (int, float))
    ):
        raise BadgeMalformedError("Badge claims failed structural validation.")

    # Reject master/wildcard identities or wildcard scopes
    if any(not isinstance(s, str) or s == "*" or s.endswith(":*") for s in scopes):
        raise BadgeUnauthorizedError("Wildcard or master scopes are prohibited.")

    revoked = db.query(RevokedBadge).filter(RevokedBadge.badge_jti == token_id).first()
    if revoked is not None:
        raise BadgeRevokedError(f"Badge '{token_id}' was revoked: {revoked.reason}")

    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if agent is None:
        raise BadgeUnauthorizedError(f"Badge references unknown agent_id={agent_id}.")
    if agent.status != "active":
        raise BadgeUnauthorizedError(
            f"Agent '{agent.name}' is disabled; badge rejected."
        )

    # Ensure token scopes never exceed current registered DB scopes
    registered_scopes = set(agent.scopes or [])
    if not set(scopes).issubset(registered_scopes):
        raise BadgeUnauthorizedError(
            f"Badge scopes exceed registered scopes for '{agent.name}'."
        )

    return VerifiedBadge(
        token_id=token_id,
        agent_id=agent.id,
        agent_name=agent.name,
        scopes=list(scopes),
        issued_at=datetime.fromtimestamp(int(issued_at_ts), tz=timezone.utc),
        expires_at=datetime.fromtimestamp(int(expires_at_ts), tz=timezone.utc),
    )


def revoke_badge(
    db: Session,
    token_id: str,
    subject: str,
    reason: str = "Manual revocation",
    revoked_by: str = "control_tower_admin",
) -> RevokedBadge:
    """Persist a revoked badge token_id in SQLite so future checks reject it."""
    existing = db.query(RevokedBadge).filter(RevokedBadge.badge_jti == token_id).first()
    if existing is not None:
        return existing

    record = RevokedBadge(
        badge_jti=token_id,
        subject=subject,
        reason=reason,
        revoked_by=revoked_by,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def check_scope(badge: VerifiedBadge, required_scopes: list[str] | str) -> bool:
    """Return True if the verified badge holds at least one required scope (or exact scope)."""
    if isinstance(required_scopes, str):
        return required_scopes in badge.scopes
    if not required_scopes:
        return False
    badge_scope_set = set(badge.scopes)
    return any(scope in badge_scope_set for scope in required_scopes)
