from __future__ import annotations

from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class ClaimSubmitJson(BaseModel):
    claim_id: int | None = None
    policy_id: int | None = None
    officer_id: str = Field(default="claims.analyst", min_length=1, max_length=120)
    document_text: str = ""
    claimed_amount: float | None = Field(default=None, ge=0.0)
    description: str | None = None


class ClaimSubmitResponse(BaseModel):
    task_id: int
    task_code: str
    thread_id: str
    claim_id: int | None
    status: str
    message: str


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_code: str
    thread_id: str
    workflow_type: str
    agent_id: int | None
    claim_id: int | None
    customer_id: int | None
    status: str
    current_node: str | None
    payload: dict[str, Any]
    result: dict[str, Any] | None
    created_by: str
    created_at: datetime
    updated_at: datetime


class ApprovalHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    approval_id: int
    task_id: int
    thread_id: str
    officer_id: str
    officer_role: str
    decision: str
    reason: str
    note: str | None
    created_at: datetime


class ApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    thread_id: str
    requested_by_agent_id: int | None
    action_type: str
    requested_amount: float | None
    reason: str
    status: str
    officer_id: str | None = None
    reviewer_id: int | None
    reviewer_note: str | None
    created_at: datetime
    decided_at: datetime | None
    claim_id: int | None = None
    claim_number: str | None = None
    task_status: str | None = None
    current_node: str | None = None


class ApprovalDetailResponse(BaseModel):
    approval: ApprovalRead
    task: TaskRead
    claim: dict[str, Any] | None = None
    risk_results: dict[str, Any] = Field(default_factory=dict)
    history: list[ApprovalHistoryRead] = Field(default_factory=list)


class ApprovalDecisionRequest(BaseModel):
    reviewer_username: str | None = None
    note: str = ""


class ApprovalDecisionResponse(BaseModel):
    approval: ApprovalRead
    task: TaskRead
    message: str
