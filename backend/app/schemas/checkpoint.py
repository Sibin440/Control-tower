from __future__ import annotations

from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class BadgeIssueRequest(BaseModel):
    agent_id: int
    expires_in_seconds: int = Field(default=900, ge=1, le=86400)
    requested_scopes: list[str] | None = None


class BadgeIssueResponse(BaseModel):
    token: str
    token_id: str
    agent_id: int
    agent_name: str
    scopes: list[str]
    issued_at: datetime
    expires_at: datetime


class BadgeVerifyRequest(BaseModel):
    token: str


class BadgeVerifyResponse(BaseModel):
    valid: bool
    token_id: str | None = None
    agent_id: int | None = None
    agent_name: str | None = None
    scopes: list[str] = Field(default_factory=list)
    issued_at: datetime | None = None
    expires_at: datetime | None = None
    error: str | None = None


class BadgeRevokeRequest(BaseModel):
    token_id: str
    subject: str
    reason: str = "Manual revocation"
    revoked_by: str = "control_tower_admin"


class BadgeRevokeResponse(BaseModel):
    revoked: bool
    token_id: str
    subject: str
    reason: str
    revoked_at: datetime


class CheckpointExecuteRequest(BaseModel):
    token: str
    tool_name: str
    params: dict[str, Any] = Field(default_factory=dict)


class CheckpointExecuteResponse(BaseModel):
    decision: str
    allowed: bool
    requires_approval: bool
    reason: str
    audit_id: int
    agent_id: int | None
    agent_name: str | None
    tool_name: str
    data: dict[str, Any] | None = None
    signature: dict[str, Any] | None = None


class RegisteredToolRead(BaseModel):
    name: str
    description: str
    required_scopes: list[str]


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: str | None = None
    sequence_no: int
    task_id: int | None = None
    thread_id: str | None = None
    agent_id: str | None = None
    node_name: str | None = None
    event_type: str = "checkpoint_decision"
    actor_type: str
    actor_id: str
    action: str
    resource_type: str
    resource_id: str
    decision: str
    reason: str = ""
    input_summary: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    details: dict[str, Any]
    prev_hash: str
    record_hash: str
    created_at: datetime


class AuditChainVerifyResponse(BaseModel):
    valid: bool
    records_checked: int
    broken_sequence_no: int | None = None
    tamper_type: str = "valid"
    failure_reason: str | None = None
