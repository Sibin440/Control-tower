from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class AgentBase(BaseModel):
    """Shared fields for ClaimGuard agent definitions."""

    name: str = Field(..., min_length=2, max_length=120)
    owner: str = Field(..., min_length=2, max_length=120)
    description: str = Field(..., min_length=4, max_length=2000)
    version: str = Field(default="1.0.0", min_length=1, max_length=32)
    scopes: list[str] = Field(default_factory=list)
    workflow_type: str = Field(..., min_length=2, max_length=64)
    workflow_id: str = Field(..., min_length=2, max_length=120)


class AgentCreate(AgentBase):
    """Payload to register a new agent in the directory."""

    status: Literal["active", "disabled"] = "active"


class AgentUpdate(BaseModel):
    """Payload to update an existing agent's metadata or permissions."""

    owner: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, min_length=4, max_length=2000)
    version: str | None = Field(default=None, min_length=1, max_length=32)
    scopes: list[str] | None = None
    workflow_type: str | None = Field(default=None, min_length=2, max_length=64)
    workflow_id: str | None = Field(default=None, min_length=2, max_length=120)


class AgentResponse(AgentBase):
    """Serialized agent record returned by Agent Directory APIs."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    selectable: bool = True
    created_at: datetime
    updated_at: datetime


class AgentListResponse(BaseModel):
    """Paginated/filtered list of registered agents."""

    items: list[AgentResponse]
    total: int


class AgentSelectResponse(BaseModel):
    """Result of selecting an agent for a workflow run."""

    selected: bool
    agent: AgentResponse
    message: str
