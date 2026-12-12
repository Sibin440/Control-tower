from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.checkpoint.badges import issue_badge
from app.checkpoint.service import checkpoint_service
from app.database.session import get_db
from app.memory.store import _is_record_expired, _serialize_memory
from app.models.agent import Agent
from app.models.governance import AgentMemory, AuditLog

router = APIRouter(prefix="/api/memory", tags=["long-term-memory"])


class MemoryWriteRequest(BaseModel):
    agent_name: str = "Claims Agent"
    owner_id: str
    team: str
    memory_key: str
    memory_value: dict[str, Any]
    namespace: str | None = None
    sensitivity: str = "internal"
    source_task_id: int | None = None
    ttl_seconds: int | None = Field(default=None, ge=1)


class MemoryReadRequest(BaseModel):
    agent_name: str = "Claims Agent"
    owner_id: str
    team: str
    memory_id: str | None = None
    memory_key: str | None = None
    namespace: str | None = None


class MemorySearchRequest(BaseModel):
    agent_name: str = "Claims Agent"
    owner_id: str
    team: str
    query: str = ""
    namespace: str | None = None
    limit: int = Field(default=20, ge=1, le=100)


class MemoryUpdateRequest(BaseModel):
    agent_name: str = "Claims Agent"
    owner_id: str
    team: str
    memory_value: dict[str, Any]


class MemoryExpireRequest(BaseModel):
    agent_name: str = "Claims Agent"
    owner_id: str
    team: str


def _badge_for_agent(db: Session, agent_name: str) -> str:
    agent = db.query(Agent).filter(Agent.name == agent_name).first()
    if agent is None or agent.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Agent '{agent_name}' is missing or disabled.",
        )
    return issue_badge(db, agent.id, expires_in_seconds=900).token


@router.get("")
def list_authorized_memory(
    owner_id: str = Query(..., description="Caller user/owner identifier"),
    team: str = Query(..., description="Caller team name"),
    include_expired: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List memory records strictly within the caller's authorized user & team namespace."""
    rows = (
        db.query(AgentMemory)
        .filter(
            AgentMemory.owner_id == owner_id.strip(),
            AgentMemory.team == team.strip(),
        )
        .order_by(AgentMemory.id.desc())
        .all()
    )
    items: list[dict[str, Any]] = []
    for row in rows:
        if not include_expired and _is_record_expired(row):
            continue
        # Never expose restricted memory values in list views
        items.append(_serialize_memory(row, hide_restricted=True))
    return items


@router.post("/write")
def write_memory_via_checkpoint(
    payload: MemoryWriteRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    token = _badge_for_agent(db, payload.agent_name)
    res = checkpoint_service.authorize_and_execute(
        db=db,
        token=token,
        tool_name="memory.write",
        params={
            "owner_id": payload.owner_id,
            "team": payload.team,
            "memory_key": payload.memory_key,
            "memory_value": payload.memory_value,
            "namespace": payload.namespace,
            "sensitivity": payload.sensitivity,
            "source_task_id": payload.source_task_id,
            "ttl_seconds": payload.ttl_seconds,
        },
    )
    if not res.allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=res.reason)
    return {"audit_id": res.audit_id, "memory": res.data}


@router.post("/read")
def read_memory_via_checkpoint(
    payload: MemoryReadRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    token = _badge_for_agent(db, payload.agent_name)
    res = checkpoint_service.authorize_and_execute(
        db=db,
        token=token,
        tool_name="memory.read",
        params={
            "owner_id": payload.owner_id,
            "team": payload.team,
            "memory_id": payload.memory_id,
            "memory_key": payload.memory_key,
            "namespace": payload.namespace,
        },
    )
    if not res.allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=res.reason)
    return {"audit_id": res.audit_id, "result": res.data}


@router.post("/search")
def search_memory_via_checkpoint(
    payload: MemorySearchRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    token = _badge_for_agent(db, payload.agent_name)
    res = checkpoint_service.authorize_and_execute(
        db=db,
        token=token,
        tool_name="memory.search",
        params={
            "owner_id": payload.owner_id,
            "team": payload.team,
            "query": payload.query,
            "namespace": payload.namespace,
            "limit": payload.limit,
        },
    )
    if not res.allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=res.reason)
    return {"audit_id": res.audit_id, "result": res.data}


@router.patch("/{memory_id}")
def update_memory_via_checkpoint(
    memory_id: str,
    payload: MemoryUpdateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    token = _badge_for_agent(db, payload.agent_name)
    res = checkpoint_service.authorize_and_execute(
        db=db,
        token=token,
        tool_name="memory.update",
        params={
            "memory_id": memory_id,
            "owner_id": payload.owner_id,
            "team": payload.team,
            "memory_value": payload.memory_value,
        },
    )
    if not res.allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=res.reason)
    return {"audit_id": res.audit_id, "memory": res.data}


@router.post("/{memory_id}/expire")
def expire_memory_via_checkpoint(
    memory_id: str,
    payload: MemoryExpireRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    token = _badge_for_agent(db, payload.agent_name)
    res = checkpoint_service.authorize_and_execute(
        db=db,
        token=token,
        tool_name="memory.expire",
        params={
            "memory_id": memory_id,
            "owner_id": payload.owner_id,
            "team": payload.team,
        },
    )
    if not res.allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=res.reason)
    return {"audit_id": res.audit_id, "result": res.data}


@router.get("/access-history")
def list_memory_access_history(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.action.like("tool:memory.%"))
        .order_by(AuditLog.sequence_no.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": log.id,
            "sequence_no": log.sequence_no,
            "actor_id": log.actor_id,
            "action": log.action,
            "resource_id": log.resource_id,
            "decision": log.decision,
            "details": log.details,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]
