from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.claims import get_checkpoint_db_path
from app.checkpoint.policy_engine import get_policy_engine
from app.config.settings import get_settings
from app.database.seed import ensure_seeded
from app.database.session import get_db, get_engine, init_db
from app.main import create_app
from app.models import Claim


@pytest.fixture()
def phase9_env(tmp_path: Path):
    db_file = tmp_path / "phase9_app.db"
    cp_file = tmp_path / "phase9_checkpoints.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    engine = get_engine(database_url=db_url)
    init_db(database_url=db_url, seed=False)
    SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

    with SessionTesting() as db:
        ensure_seeded(db, export_dir=None)

    def override_get_db():
        db = SessionTesting()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_checkpoint_db_path] = lambda: cp_file.as_posix()

    with TestClient(app) as client:
        yield client, SessionTesting

    engine.dispose()


def test_operator_login_me_and_expired_token_rejected(phase9_env) -> None:
    client, _ = phase9_env

    # Valid login
    login_res = client.post(
        "/api/auth/login",
        json={"username": "control.admin", "password": "demo-password"},
    )
    assert login_res.status_code == 200
    body = login_res.json()
    assert body["is_admin"] is True
    assert body["can_approve"] is True
    token = body["token"]

    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "control.admin"

    # Expired token returns 401
    past = int((datetime.now(timezone.utc) - timedelta(minutes=10)).timestamp())
    expired = jwt.encode(
        {
            "actor_type": "human_operator",
            "username": "control.admin",
            "exp": past,
        },
        get_settings().jwt_secret,
        algorithm="HS256",
    )
    exp_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert exp_res.status_code == 401


def test_overview_claim_detail_and_sse_task_stream(phase9_env) -> None:
    client, SessionTesting = phase9_env
    with SessionTesting() as db:
        claim = db.query(Claim).first()
        assert claim is not None
        claim_id = claim.id

    sub = client.post(
        "/api/claims/submit",
        json={"claim_id": claim_id, "officer_id": "claims.analyst"},
    )
    assert sub.status_code == 202

    ov = client.get("/api/overview")
    assert ov.status_code == 200
    assert ov.json()["total_claims"] == 200
    assert ov.json()["active_agents"] == 6
    assert ov.json()["audit_chain_valid"] is True

    detail = client.get(f"/api/claims/{claim_id}")
    assert detail.status_code == 200
    assert detail.json()["claim"]["id"] == claim_id
    assert detail.json()["latest_task"] is not None

    sse = client.get("/api/tasks/stream", params={"once": True})
    assert sse.status_code == 200
    assert "text/event-stream" in sse.headers["content-type"]
    assert "event: task_update" in sse.text
    assert "data:" in sse.text


def test_policy_edit_restricted_to_admin(phase9_env) -> None:
    client, _ = phase9_env
    analyst_tok = client.post(
        "/api/auth/login",
        json={"username": "claims.analyst", "password": "demo-password"},
    ).json()["token"]
    admin_tok = client.post(
        "/api/auth/login",
        json={"username": "control.admin", "password": "demo-password"},
    ).json()["token"]

    # Non-admin denied (403)
    deny_res = client.put(
        "/api/checkpoint/policy",
        headers={"Authorization": f"Bearer {analyst_tok}"},
        json={
            "auto_approve_max_amount": 30000.0,
            "hard_max_amount": 500000.0,
            "payment_above_amount": 30000.0,
        },
    )
    assert deny_res.status_code == 403

    # Admin succeeds and restores original threshold
    ok_res = client.put(
        "/api/checkpoint/policy",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "auto_approve_max_amount": 30000.0,
            "hard_max_amount": 500000.0,
            "payment_above_amount": 30000.0,
        },
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["payment_limits"]["auto_approve_max_amount"] == 30000.0

    # Restore default 25000.0 so other tests remain consistent
    restore = client.put(
        "/api/checkpoint/policy",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "auto_approve_max_amount": 25000.0,
            "hard_max_amount": 500000.0,
            "payment_above_amount": 25000.0,
        },
    )
    assert restore.status_code == 200
    assert get_policy_engine().raw_policy["payment_limits"]["auto_approve_max_amount"] == 25000.0
