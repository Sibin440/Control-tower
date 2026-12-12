from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4
from sqlalchemy.orm import Session

from app.models.governance import AgentMemory


class MemoryGovernanceError(PermissionError):
    """Raised when namespace isolation, sensitivity, or secret rules block memory access."""


FORBIDDEN_APPROVAL_KEYS = {
    "approval_status",
    "approval_id",
    "approved_by_user_id",
    "payment_authorized",
    "human_approval",
    "approval_decision",
}

FORBIDDEN_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("raw_aadhaar", re.compile(r"\b(?:TEST-AADHAAR-)?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b", re.IGNORECASE)),
    ("raw_pan", re.compile(r"\b(?:TEST-PAN-)?[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b")),
    ("secret_field_name", re.compile(r'"?(?:password|jwt_secret|hmac_secret|api_key|secret_key|private_key)"?\s*:', re.IGNORECASE)),
]


def build_namespace(team: str, owner_id: str, agent_id: int) -> str:
    """Build canonical user/team/agent namespace string."""
    clean_team = team.strip().lower().replace(" ", "_")
    clean_owner = owner_id.strip().lower()
    return f"team:{clean_team}/user:{clean_owner}/agent:{agent_id}"


def _normalize_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _is_record_expired(entry: AgentMemory, now: datetime | None = None) -> bool:
    if entry.is_expired:
        return True
    exp = _normalize_dt(entry.expires_at)
    if exp is None:
        return False
    ref = now or datetime.now(timezone.utc)
    return exp <= ref


def validate_memory_payload(key: str, value: dict[str, Any]) -> None:
    """Ensure raw PII, secrets, passwords, API keys, JWTs, and task approvals are never stored."""
    if not isinstance(value, dict):
        raise MemoryGovernanceError("Memory value must be a JSON object.")

    all_keys = {key.lower()} | {str(k).lower() for k in value.keys()}
    bad_approval = all_keys & FORBIDDEN_APPROVAL_KEYS
    if bad_approval:
        raise MemoryGovernanceError(
            f"Storing task approval state in long-term memory is prohibited: {sorted(bad_approval)}"
        )

    for k in value.keys():
        if str(k).lower() in {"password", "jwt_secret", "hmac_secret", "api_key", "aadhaar", "pan", "synthetic_aadhaar", "synthetic_pan"}:
            raise MemoryGovernanceError(f"Sensitive key '{k}' cannot be stored in long-term memory.")

    serialized = json.dumps({"key": key, "value": value}, default=str)
    for label, pattern in FORBIDDEN_SECRET_PATTERNS:
        if pattern.search(serialized):
            raise MemoryGovernanceError(
                f"Sensitive pattern ({label}) cannot be stored in long-term memory."
            )


def _authorize_namespace_access(
    entry: AgentMemory,
    caller_owner_id: str,
    caller_team: str,
    caller_agent_id: int,
) -> None:
    """Enforce strict user and team namespace boundaries."""
    clean_caller_owner = caller_owner_id.strip().lower()
    clean_caller_team = caller_team.strip().lower()
    entry_owner = (entry.owner_id or "").strip().lower()
    entry_team = (entry.team or "").strip().lower()

    if entry_team != clean_caller_team:
        raise MemoryGovernanceError(
            f"Cross-team memory access denied: caller team '{caller_team}' cannot access '{entry.team}'."
        )

    if entry_owner != clean_caller_owner:
        raise MemoryGovernanceError(
            f"Cross-user memory access denied: user '{caller_owner_id}' cannot access '{entry.owner_id}' memory."
        )

    if entry.sensitivity == "restricted" and entry.agent_id is not None and entry.agent_id != caller_agent_id:
        raise MemoryGovernanceError(
            "Restricted agent memory cannot be accessed by a different agent."
        )


def _serialize_memory(entry: AgentMemory, hide_restricted: bool = False) -> dict[str, Any]:
    return {
        "id": entry.id,
        "memory_id": entry.memory_id,
        "namespace": entry.namespace,
        "team": entry.team,
        "owner_id": entry.owner_id,
        "agent_id": entry.agent_id,
        "key": entry.memory_key,
        "value": {"redacted": "[RESTRICTED_VALUE_HIDDEN]"} if (hide_restricted and entry.sensitivity == "restricted") else entry.memory_value,
        "sensitivity": entry.sensitivity,
        "source_task_id": entry.source_task_id,
        "is_expired": _is_record_expired(entry),
        "expires_at": entry.expires_at.isoformat() if entry.expires_at else None,
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
        "updated_at": entry.updated_at.isoformat() if entry.updated_at else None,
    }


class LongTermMemoryStore:
    """Persistent namespace-isolated long-term memory store (LangGraph Store semantics)."""

    def write(
        self,
        db: Session,
        owner_id: str,
        team: str,
        agent_id: int,
        key: str,
        value: dict[str, Any],
        namespace: str | None = None,
        sensitivity: str = "internal",
        source_task_id: int | None = None,
        ttl_seconds: int | None = None,
        expires_at: datetime | None = None,
    ) -> dict[str, Any]:
        validate_memory_payload(key, value)
        expected_ns = build_namespace(team, owner_id, agent_id)
        if namespace and namespace != expected_ns:
            # Verify caller is not trying to spoof another user or team's namespace
            if f"user:{owner_id.strip().lower()}" not in namespace.lower() or f"team:{team.strip().lower().replace(' ', '_')}" not in namespace.lower():
                raise MemoryGovernanceError(
                    f"Cannot write outside authorized namespace '{expected_ns}'."
                )
        final_ns = namespace or expected_ns

        exp_dt = expires_at
        if exp_dt is None and ttl_seconds is not None:
            exp_dt = datetime.now(timezone.utc) + timedelta(seconds=int(ttl_seconds))

        entry = AgentMemory(
            memory_id=f"mem-{uuid4().hex[:12]}",
            namespace=final_ns,
            team=team.strip(),
            owner_id=owner_id.strip(),
            agent_id=agent_id,
            memory_key=key.strip(),
            memory_value=value,
            sensitivity=sensitivity,
            source_task_id=source_task_id,
            is_expired=False,
            expires_at=exp_dt,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return _serialize_memory(entry)

    def read(
        self,
        db: Session,
        owner_id: str,
        team: str,
        agent_id: int,
        memory_id: str | None = None,
        key: str | None = None,
        namespace: str | None = None,
    ) -> dict[str, Any]:
        query = db.query(AgentMemory)
        if memory_id:
            query = query.filter(AgentMemory.memory_id == memory_id)
        elif key:
            query = query.filter(AgentMemory.memory_key == key)
        if namespace:
            query = query.filter(AgentMemory.namespace == namespace)

        records = query.order_by(AgentMemory.id.desc()).all()
        if not records:
            return {"found": False, "items": []}

        # Enforce namespace isolation explicitly if caller targeted another user/team record
        authorized_items: list[dict[str, Any]] = []
        now = datetime.now(timezone.utc)
        for rec in records:
            _authorize_namespace_access(rec, owner_id, team, agent_id)
            if not _is_record_expired(rec, now):
                authorized_items.append(_serialize_memory(rec))

        return {"found": len(authorized_items) > 0, "items": authorized_items}

    def search(
        self,
        db: Session,
        owner_id: str,
        team: str,
        agent_id: int,
        query_text: str = "",
        namespace: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        if namespace:
            if f"team:{team.strip().lower().replace(' ', '_')}" not in namespace.lower():
                raise MemoryGovernanceError("Cross-team namespace search denied.")
            if f"user:{owner_id.strip().lower()}" not in namespace.lower():
                raise MemoryGovernanceError("Cross-user namespace search denied.")

        q = db.query(AgentMemory).filter(
            AgentMemory.team == team.strip(),
            AgentMemory.owner_id == owner_id.strip(),
        )
        if namespace:
            q = q.filter(AgentMemory.namespace == namespace)

        now = datetime.now(timezone.utc)
        needle = query_text.strip().lower()
        results: list[dict[str, Any]] = []
        for rec in q.order_by(AgentMemory.id.desc()).all():
            if _is_record_expired(rec, now):
                continue
            if rec.sensitivity == "restricted" and rec.agent_id is not None and rec.agent_id != agent_id:
                continue
            if needle:
                haystack = f"{rec.memory_key} {json.dumps(rec.memory_value, default=str)}".lower()
                if needle not in haystack:
                    continue
            results.append(_serialize_memory(rec))
            if len(results) >= limit:
                break

        return {"namespace": namespace or build_namespace(team, owner_id, agent_id), "items": results, "count": len(results)}

    def update(
        self,
        db: Session,
        memory_id: str,
        owner_id: str,
        team: str,
        agent_id: int,
        value: dict[str, Any],
    ) -> dict[str, Any]:
        entry = db.query(AgentMemory).filter(AgentMemory.memory_id == memory_id).first()
        if entry is None:
            raise LookupError(f"Memory '{memory_id}' not found.")
        _authorize_namespace_access(entry, owner_id, team, agent_id)
        if _is_record_expired(entry):
            raise MemoryGovernanceError(f"Cannot update expired memory '{memory_id}'.")
        validate_memory_payload(entry.memory_key, value)

        entry.memory_value = value
        entry.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(entry)
        return _serialize_memory(entry)

    def expire(
        self,
        db: Session,
        memory_id: str,
        owner_id: str,
        team: str,
        agent_id: int,
    ) -> dict[str, Any]:
        entry = db.query(AgentMemory).filter(AgentMemory.memory_id == memory_id).first()
        if entry is None:
            raise LookupError(f"Memory '{memory_id}' not found.")
        _authorize_namespace_access(entry, owner_id, team, agent_id)
        now = datetime.now(timezone.utc)
        entry.is_expired = True
        entry.expires_at = now
        entry.updated_at = now
        db.commit()
        db.refresh(entry)
        return {"memory_id": entry.memory_id, "expired": True, "expires_at": now.isoformat()}


memory_store = LongTermMemoryStore()
