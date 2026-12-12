from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter

from app.checkpoint.langgraph_checkpointer import check_checkpointer_connection
from app.config.settings import get_settings
from app.database.session import check_db_connection
from app.graphs.ping_graph import get_ping_state, run_ping_graph
from app.schemas.health import GraphHealthResponse, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Return service, SQLite database, and LangGraph checkpointer health."""
    settings = get_settings()
    db_ok = check_db_connection()
    cp_ok = check_checkpointer_connection()
    overall = "healthy" if (db_ok and cp_ok) else "degraded"

    return HealthResponse(
        status=overall,
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database="connected" if db_ok else "error",
        checkpointer="connected" if cp_ok else "error",
        timestamp=datetime.now(timezone.utc),
    )


@router.post("/health/graph", response_model=GraphHealthResponse)
def graph_health_check() -> GraphHealthResponse:
    """Run the Phase 0 Ping StateGraph and confirm checkpoint persistence."""
    thread_id = f"health-{uuid4().hex[:8]}"
    result = run_ping_graph(thread_id=thread_id, message="phase0-ping")
    persisted = get_ping_state(thread_id=thread_id) or {}

    return GraphHealthResponse(
        thread_id=thread_id,
        executed_status=result["status"],
        persisted_status=str(persisted.get("status", "missing")),
        steps=list(persisted.get("steps", result["steps"])),
        message=str(persisted.get("message", result["message"])),
    )
