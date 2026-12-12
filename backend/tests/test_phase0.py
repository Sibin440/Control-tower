from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.checkpoint.langgraph_checkpointer import check_checkpointer_connection
from app.database.session import check_db_connection, init_db
from app.graphs.ping_graph import get_ping_state, run_ping_graph
from app.main import create_app


def test_sqlite_initialization(tmp_path: Path) -> None:
    db_file = tmp_path / "test_app.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    init_db(database_url=db_url)
    assert db_file.exists()
    assert check_db_connection(database_url=db_url) is True


def test_langgraph_execution_and_checkpoint_persistence(tmp_path: Path) -> None:
    cp_file = tmp_path / "test_checkpoints.db"
    thread_id = "test-thread-001"

    result = run_ping_graph(
        thread_id=thread_id,
        message="hello-claimguard",
        db_path=cp_file.as_posix(),
    )

    assert result["status"] == "completed"
    assert result["steps"] == ["validated", "completed"]
    assert result["message"] == "ack:hello-claimguard"
    assert check_checkpointer_connection(db_path=cp_file.as_posix()) is True

    persisted = get_ping_state(thread_id=thread_id, db_path=cp_file.as_posix())
    assert persisted is not None
    assert persisted["status"] == "completed"
    assert persisted["steps"] == ["validated", "completed"]
    assert persisted["message"] == "ack:hello-claimguard"


def test_health_endpoint_and_cors() -> None:
    app = create_app()
    with TestClient(app) as client:
        response = client.get("/health", headers={"Origin": "http://localhost:5173"})
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["database"] == "connected"
        assert data["checkpointer"] == "connected"
        assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_graph_health_endpoint() -> None:
    app = create_app()
    with TestClient(app) as client:
        response = client.post("/health/graph")
        assert response.status_code == 200
        data = response.json()
        assert data["executed_status"] == "completed"
        assert data["persisted_status"] == "completed"
        assert data["steps"] == ["validated", "completed"]
        assert data["message"] == "ack:phase0-ping"
