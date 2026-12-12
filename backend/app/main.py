from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.agents import router as agents_router
from app.api.audit import router as audit_router
from app.api.auth import router as auth_router
from app.api.checkpoint import router as checkpoint_router
from app.api.claims import router as claims_router
from app.api.health import router as health_router
from app.api.loans import router as loans_router
from app.api.memory import router as memory_router
from app.api.security import router as security_router
from app.api.synthetic import router as synthetic_router
from app.api.workflows import router as workflows_router
from app.checkpoint.langgraph_checkpointer import create_checkpointer
from app.config.settings import get_settings
from app.database.session import init_db
from app.runner.claims_runner import recover_pending_tasks


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize SQLite database, synthetic baseline data, and LangGraph checkpoint storage."""
    init_db(seed=True)
    _, conn = create_checkpointer()
    conn.close()
    recover_pending_tasks()
    yield


def create_app() -> FastAPI:
    """Create and configure the ClaimGuard FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(agents_router)
    app.include_router(synthetic_router)
    app.include_router(checkpoint_router)
    app.include_router(claims_router)
    app.include_router(loans_router)
    app.include_router(workflows_router)
    app.include_router(security_router)
    app.include_router(memory_router)
    app.include_router(audit_router)
    return app


app = create_app()
