from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import get_settings
import app.models  # noqa: F401 - register all SQLAlchemy models on Base.metadata
from app.models.system import Base, SystemHeartbeat

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine(database_url: str | None = None) -> Engine:
    """Create or return the SQLAlchemy engine."""
    global _engine, _SessionLocal
    if _engine is None or database_url is not None:
        url = database_url or get_settings().database_url
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)
        if database_url is not None:
            return engine
        _engine = engine
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine, future=True)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return configured SQLAlchemy session factory."""
    if _SessionLocal is None:
        get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def init_db(database_url: str | None = None, seed: bool = True) -> None:
    """Initialize all database tables and optionally seed default agents and synthetic data."""
    engine = get_engine(database_url)
    Base.metadata.create_all(bind=engine)
    # Safely add Phase 4 column on pre-existing SQLite approvals table if missing
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(approvals)")).fetchall()
            }
            if cols and "officer_id" not in cols:
                conn.execute(text("ALTER TABLE approvals ADD COLUMN officer_id VARCHAR(120)"))

            mem_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(agent_memory)")).fetchall()
            }
            if mem_cols:
                if "memory_id" not in mem_cols:
                    conn.execute(text("ALTER TABLE agent_memory ADD COLUMN memory_id VARCHAR(64)"))
                if "owner_id" not in mem_cols:
                    conn.execute(text("ALTER TABLE agent_memory ADD COLUMN owner_id VARCHAR(120) DEFAULT 'system'"))
                if "sensitivity" not in mem_cols:
                    conn.execute(text("ALTER TABLE agent_memory ADD COLUMN sensitivity VARCHAR(32) DEFAULT 'internal'"))
                if "source_task_id" not in mem_cols:
                    conn.execute(text("ALTER TABLE agent_memory ADD COLUMN source_task_id INTEGER"))
                if "is_expired" not in mem_cols:
                    conn.execute(text("ALTER TABLE agent_memory ADD COLUMN is_expired BOOLEAN DEFAULT 0"))
                if "expires_at" not in mem_cols:
                    conn.execute(text("ALTER TABLE agent_memory ADD COLUMN expires_at DATETIME"))

            audit_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(audit_logs)")).fetchall()
            }
            if audit_cols:
                if "event_id" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN event_id VARCHAR(64)"))
                if "task_id" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN task_id INTEGER"))
                if "thread_id" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN thread_id VARCHAR(128)"))
                if "agent_id" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN agent_id VARCHAR(120)"))
                if "node_name" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN node_name VARCHAR(120)"))
                if "event_type" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN event_type VARCHAR(80) DEFAULT 'checkpoint_decision'"))
                if "reason" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN reason TEXT DEFAULT ''"))
                if "input_summary" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN input_summary JSON DEFAULT '{}'"))
                if "output_summary" not in audit_cols:
                    conn.execute(text("ALTER TABLE audit_logs ADD COLUMN output_summary JSON DEFAULT '{}'"))

    # Safely add new LoanApplication two-tier/OCR columns across SQLite and MySQL
    inspector = inspect(engine)
    if inspector.has_table("loan_applications"):
        loan_cols = {col["name"] for col in inspector.get_columns("loan_applications")}
        json_type = "JSON"
        dt_type = "DATETIME"
        loan_migrations = [
            ("document_files", json_type),
            ("workflow_mode", "VARCHAR(32) NOT NULL DEFAULT 'legacy_auto'"),
            ("applicant_username", "VARCHAR(120)"),
            ("verification_report", json_type),
            ("agent_decision", "VARCHAR(32)"),
            ("agent_reviewer", "VARCHAR(120)"),
            ("agent_notes", "TEXT"),
            ("agent_decided_at", dt_type),
            ("manager_decision", "VARCHAR(32)"),
            ("manager_reviewer", "VARCHAR(120)"),
            ("manager_notes", "TEXT"),
            ("manager_decided_at", dt_type),
        ]
        with engine.begin() as conn:
            for col_name, col_ddl in loan_migrations:
                if col_name not in loan_cols:
                    conn.execute(text(f"ALTER TABLE loan_applications ADD COLUMN {col_name} {col_ddl}"))

    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    with session_factory() as db:
        existing = db.query(SystemHeartbeat).first()
        if existing is None:
            db.add(SystemHeartbeat(service_name="claimguard-backend", status="initialized"))
            db.commit()
        if seed:
            from app.database.seed import ensure_seeded

            export_dir = Path(__file__).resolve().parents[3] / "data" / "synthetic"
            ensure_seeded(db, export_dir=export_dir)


def check_db_connection(database_url: str | None = None) -> bool:
    """Verify SQLite/SQLAlchemy connectivity."""
    try:
        engine = get_engine(database_url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a SQLAlchemy session."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
