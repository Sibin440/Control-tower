from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response model for the FastAPI health check endpoint."""

    status: str
    service: str
    version: str
    environment: str
    database: str
    checkpointer: str
    timestamp: datetime


class GraphHealthResponse(BaseModel):
    """Response model for verifying LangGraph execution and checkpoint persistence."""

    thread_id: str
    executed_status: str
    persisted_status: str
    steps: list[str]
    message: str
