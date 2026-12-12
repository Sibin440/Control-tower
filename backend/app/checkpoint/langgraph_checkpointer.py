from __future__ import annotations

import sqlite3
from pathlib import Path
from langgraph.checkpoint.sqlite import SqliteSaver

from app.config.settings import get_settings


def _ensure_parent_dir(db_path: str) -> None:
    if db_path != ":memory:":
        Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


def create_sqlite_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Create a SQLite connection suitable for LangGraph SqliteSaver."""
    target = db_path or get_settings().checkpoint_db_path
    _ensure_parent_dir(target)
    return sqlite3.connect(target, check_same_thread=False)


def create_checkpointer(db_path: str | None = None) -> tuple[SqliteSaver, sqlite3.Connection]:
    """Initialize LangGraph SqliteSaver and ensure its checkpoint tables exist."""
    conn = create_sqlite_connection(db_path)
    saver = SqliteSaver(conn)
    saver.setup()
    return saver, conn


def check_checkpointer_connection(db_path: str | None = None) -> bool:
    """Verify that the LangGraph checkpoint SQLite store can be opened and initialized."""
    conn: sqlite3.Connection | None = None
    try:
        _, conn = create_checkpointer(db_path)
        cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='checkpoints'")
        return cursor.fetchone() is not None
    except Exception:
        return False
    finally:
        if conn is not None:
            conn.close()
