from __future__ import annotations

from datetime import date
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.api.claims import get_checkpoint_db_path
from app.audit.recorder import audit_recorder, verify_audit_chain
from app.database.seed import ensure_seeded
from app.database.session import get_db, get_engine, init_db
from app.main import create_app
from app.models import Claim, Customer, PaymentTransaction, Policy
from app.models.governance import AuditLog


@pytest.fixture()
def phase8_env(tmp_path: Path):
    db_file = tmp_path / "phase8_app.db"
    cp_file = tmp_path / "phase8_checkpoints.db"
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
        yield client, SessionTesting, engine

    engine.dispose()


def _create_claim(db, amount: float, suffix: str) -> Claim:
    customer = Customer(
        customer_code=f"CUST-P8-{suffix}",
        full_name=f"Audit Test Customer {suffix}",
        email=f"audit.{suffix}@synthetic.local",
        phone="+91-9000055555",
        dob=date(1990, 2, 18),
        address="10 Audit Plaza, Bengaluru",
        synthetic_aadhaar=f"TEST-AADHAAR-4444-5555-{suffix[:4].ljust(4, '0')}",
        synthetic_pan=f"TEST-PAN-AUDIT{suffix[:4].ljust(4, '9')}X",
        is_synthetic=True,
        kyc_status="verified",
        risk_tier="low",
    )
    db.add(customer)
    db.flush()

    policy = Policy(
        policy_number=f"POL-P8-{suffix}",
        customer_id=customer.id,
        policy_type="health",
        coverage_limit=500000.0,
        deductible=500.0,
        premium_amount=7500.0,
        status="active",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
    )
    db.add(policy)
    db.flush()

    claim = Claim(
        claim_number=f"CLM-P8-{suffix}",
        customer_id=customer.id,
        policy_id=policy.id,
        claim_type="health",
        incident_date=date(2026, 7, 1),
        claimed_amount=amount,
        description="Synthetic audit test medical claim",
        invoice_number=f"INV-P8-{suffix}",
        provider_name="Metro Test Diagnostics",
        status="submitted",
        fraud_flag=False,
        fraud_score=0.05,
        is_duplicate=False,
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return claim


def test_full_claim_timeline_exists_and_replay_does_not_reexecute_payment(phase8_env) -> None:
    client, SessionTesting, _ = phase8_env
    with SessionTesting() as db:
        claim_id = _create_claim(db, 14000.0, "AUD01").id

    sub = client.post(
        "/api/claims/submit",
        json={"claim_id": claim_id, "officer_id": "claims.analyst"},
    )
    assert sub.status_code == 202
    thread_id = sub.json()["thread_id"]

    replay_res = client.get(f"/api/audit/replay/{thread_id}")
    assert replay_res.status_code == 200
    replay = replay_res.json()
    assert replay["read_only_replay"] is True
    assert replay["reexecuted_side_effects"] is False
    assert replay["chain_verification"]["valid"] is True
    assert len(replay["payments"]) == 1

    event_types = {e["event_type"] for e in replay["events"]}
    assert "task_created" in event_types
    assert "graph_start" in event_types
    assert "node_execution" in event_types
    assert "checkpoint_decision" in event_types
    assert "agent_communication" in event_types
    assert "memory_access" in event_types
    assert "payment_execution" in event_types
    assert "graph_completion" in event_types

    # Every event has mandatory Black Box hash fields
    for ev in replay["events"]:
        assert ev["event_id"].startswith("evt-")
        assert ev["prev_hash"]
        assert ev["record_hash"]

    # Repeated replay calls never duplicate payments
    client.get(f"/api/audit/replay/{thread_id}")
    client.get(f"/api/audit/replay/{thread_id}")
    with SessionTesting() as db:
        assert db.query(PaymentTransaction).filter(PaymentTransaction.claim_id == claim_id).count() == 1


def test_modified_record_fails_verification(phase8_env) -> None:
    client, SessionTesting, engine = phase8_env
    with SessionTesting() as db:
        for i in range(3):
            audit_recorder.record(
                db=db,
                actor_type="workflow",
                actor_id="Claims Agent",
                action=f"test.step.{i}",
                resource_type="claim",
                resource_id=str(i),
                decision="ALLOW",
                reason="Initial valid reason",
            )
        assert verify_audit_chain(db).valid is True

    # Tamper directly with row #2 in SQLite
    with engine.begin() as conn:
        conn.execute(text("UPDATE audit_logs SET reason = 'TAMPERED_REASON' WHERE sequence_no = 2"))

    verify_res = client.get("/api/audit/verify").json()
    assert verify_res["valid"] is False
    assert verify_res["tamper_type"] == "modified_record"
    assert verify_res["broken_sequence_no"] == 2


def test_deleted_and_reordered_events_fail_verification(tmp_path: Path) -> None:
    # 1. Deleted event breaks chain
    db1_url = f"sqlite:///{(tmp_path / 'del.db').as_posix()}"
    eng1 = get_engine(database_url=db1_url)
    init_db(database_url=db1_url, seed=False)
    S1 = sessionmaker(bind=eng1, future=True)
    with S1() as db:
        for i in range(4):
            audit_recorder.record(db, "workflow", "Claims Agent", f"act.{i}", "task", str(i), "ALLOW")
        row2 = db.query(AuditLog).filter(AuditLog.sequence_no == 2).first()
        assert row2 is not None
        db.delete(row2)
        db.commit()
        res1 = verify_audit_chain(db)
        assert res1.valid is False
        assert res1.tamper_type == "deleted_or_reordered"
    eng1.dispose()

    # 2. Reordered / swapped prev_hash or sequence_no breaks chain
    db2_url = f"sqlite:///{(tmp_path / 'reord.db').as_posix()}"
    eng2 = get_engine(database_url=db2_url)
    init_db(database_url=db2_url, seed=False)
    S2 = sessionmaker(bind=eng2, future=True)
    with S2() as db:
        for i in range(3):
            audit_recorder.record(db, "workflow", "Claims Agent", f"act.{i}", "task", str(i), "ALLOW")
    with eng2.begin() as conn:
        conn.execute(text("UPDATE audit_logs SET prev_hash = 'deadbeef' WHERE sequence_no = 3"))
    with S2() as db:
        res2 = verify_audit_chain(db)
        assert res2.valid is False
        assert res2.tamper_type == "broken_prev_hash"
    eng2.dispose()
