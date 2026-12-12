from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.claims import get_checkpoint_db_path
from app.database.seed import ensure_seeded
from app.database.session import get_db, get_engine, init_db
from app.main import create_app
from app.memory.store import memory_store
from app.models import Agent, Claim, Customer, Policy
from app.models.governance import AgentMemory


@pytest.fixture()
def phase7_env(tmp_path: Path):
    db_file = tmp_path / "phase7_app.db"
    cp_file = tmp_path / "phase7_checkpoints.db"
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


def _create_clean_claim(
    db,
    suffix: str,
    amount: float = 10500.0,
    provider_name: str = "Apex Synthetic Care Hospital",
) -> Claim:
    customer = Customer(
        customer_code=f"CUST-P7-{suffix}",
        full_name=f"Memory Test Customer {suffix}",
        email=f"mem.{suffix}@synthetic.local",
        phone="+91-9000066666",
        dob=date(1989, 11, 2),
        address="80 Memory Blvd, Bengaluru",
        synthetic_aadhaar=f"TEST-AADHAAR-3333-4444-{suffix[:4].ljust(4, '0')}",
        synthetic_pan=f"TEST-PAN-MEMRY{suffix[:4].ljust(4, '9')}B",
        is_synthetic=True,
        kyc_status="verified",
        risk_tier="low",
    )
    db.add(customer)
    db.flush()

    policy = Policy(
        policy_number=f"POL-P7-{suffix}",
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
        claim_number=f"CLM-P7-{suffix}",
        customer_id=customer.id,
        policy_id=policy.id,
        claim_type="health",
        incident_date=date(2026, 6, 1),
        claimed_amount=amount,
        description=f"Synthetic outpatient visit {suffix}",
        invoice_number=f"INV-P7-{suffix}",
        provider_name=provider_name,
        status="submitted",
        fraud_flag=False,
        fraud_score=0.05,
        is_duplicate=False,
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return claim


def test_memory_persists_across_threads_and_workflows(phase7_env) -> None:
    client, SessionTesting = phase7_env
    with SessionTesting() as db:
        c1_id = _create_clean_claim(db, "MEM01", amount=10500.0, provider_name="Apex Synthetic Care Hospital").id
        c2_id = _create_clean_claim(db, "MEM02", amount=11800.0, provider_name="Shield Health Clinic").id

    # Run workflow 1 (thread 1) -> saves permitted completion memory
    sub1 = client.post(
        "/api/claims/submit",
        json={"claim_id": c1_id, "officer_id": "claims.analyst"},
    )
    assert sub1.status_code == 202
    t1_id = sub1.json()["task_id"]
    assert client.get(f"/api/tasks/{t1_id}").json()["status"] == "completed"

    # Run separate workflow 2 (thread 2) for same officer -> loads stored memory from Store
    sub2 = client.post(
        "/api/claims/submit",
        json={"claim_id": c2_id, "officer_id": "claims.analyst"},
    )
    assert sub2.status_code == 202
    t2_id = sub2.json()["task_id"]
    assert sub1.json()["thread_id"] != sub2.json()["thread_id"]
    assert client.get(f"/api/tasks/{t2_id}").json()["status"] == "completed"

    # Verify memory exists via API and access history recorded reads & writes
    mem_list = client.get(
        "/api/memory",
        params={"owner_id": "claims.analyst", "team": "Claims Team"},
    ).json()
    assert len(mem_list) >= 2
    assert any(m["source_task_id"] == t1_id for m in mem_list)

    history = client.get("/api/memory/access-history").json()
    actions = {h["action"] for h in history}
    assert "tool:memory.write" in actions
    assert "tool:memory.search" in actions


def test_user_a_cannot_read_user_b_memory(phase7_env) -> None:
    client, _ = phase7_env
    write_res = client.post(
        "/api/memory/write",
        json={
            "agent_name": "Claims Agent",
            "owner_id": "user.alice",
            "team": "Claims Team",
            "memory_key": "alice_provider_note",
            "memory_value": {"note": "Alice private provider summary"},
        },
    )
    assert write_res.status_code == 200
    mem_id = write_res.json()["memory"]["memory_id"]

    # User B tries to read Alice's memory_id -> 403 Forbidden
    read_b = client.post(
        "/api/memory/read",
        json={
            "agent_name": "Claims Agent",
            "owner_id": "user.bob",
            "team": "Claims Team",
            "memory_id": mem_id,
        },
    )
    assert read_b.status_code == 403
    assert "cross-user" in read_b.json()["detail"].lower()


def test_restricted_team_memory_is_denied(phase7_env) -> None:
    client, _ = phase7_env
    write_fraud = client.post(
        "/api/memory/write",
        json={
            "agent_name": "Fraud Check Agent",
            "owner_id": "fraud.reviewer",
            "team": "Fraud Team",
            "memory_key": "fraud_pattern_note",
            "memory_value": {"pattern": "repeated_weekend_billing"},
            "sensitivity": "restricted",
        },
    )
    assert write_fraud.status_code == 200
    mem_id = write_fraud.json()["memory"]["memory_id"]

    # Claims Team / Claims Agent attempts to read Fraud Team restricted memory -> 403
    cross_team = client.post(
        "/api/memory/read",
        json={
            "agent_name": "Claims Agent",
            "owner_id": "fraud.reviewer",
            "team": "Claims Team",
            "memory_id": mem_id,
        },
    )
    assert cross_team.status_code == 403
    assert "cross-team" in cross_team.json()["detail"].lower()


def test_expired_memory_is_unavailable(phase7_env) -> None:
    client, SessionTesting = phase7_env
    w = client.post(
        "/api/memory/write",
        json={
            "agent_name": "Claims Agent",
            "owner_id": "claims.analyst",
            "team": "Claims Team",
            "memory_key": "short_lived_context",
            "memory_value": {"summary": "Temporary observation"},
            "ttl_seconds": 3600,
        },
    )
    assert w.status_code == 200
    mem_id = w.json()["memory"]["memory_id"]

    # Expire via Checkpoint API
    exp = client.post(
        f"/api/memory/{mem_id}/expire",
        json={"agent_name": "Claims Agent", "owner_id": "claims.analyst", "team": "Claims Team"},
    )
    assert exp.status_code == 200
    assert exp.json()["result"]["expired"] is True

    # Reading expired memory yields found=False / empty items
    read_exp = client.post(
        "/api/memory/read",
        json={
            "agent_name": "Claims Agent",
            "owner_id": "claims.analyst",
            "team": "Claims Team",
            "memory_id": mem_id,
        },
    )
    assert read_exp.status_code == 200
    assert read_exp.json()["result"]["found"] is False
    assert read_exp.json()["result"]["items"] == []

    # Pre-expired timestamp is also excluded from search
    with SessionTesting() as db:
        claims_agent = db.query(Agent).filter(Agent.name == "Claims Agent").first()
        assert claims_agent is not None
        memory_store.write(
            db=db,
            owner_id="claims.analyst",
            team="Claims Team",
            agent_id=claims_agent.id,
            key="already_past_ttl",
            value={"info": "stale"},
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        )
        srch = memory_store.search(
            db=db,
            owner_id="claims.analyst",
            team="Claims Team",
            agent_id=claims_agent.id,
            query_text="stale",
        )
        assert srch["count"] == 0


def test_sensitive_data_and_approvals_cannot_be_stored(phase7_env) -> None:
    client, SessionTesting = phase7_env
    forbidden_payloads = [
        {"key": "bad_aadhaar", "val": {"id": "TEST-AADHAAR-1234-5678-9012"}},
        {"key": "bad_pan", "val": {"pan_val": "ABCDE1234F"}},
        {"key": "bad_secret", "val": {"jwt_secret": "super-secret-value"}},
        {"key": "bad_approval", "val": {"approval_status": "approved", "amount": 90000}},
    ]

    for item in forbidden_payloads:
        res = client.post(
            "/api/memory/write",
            json={
                "agent_name": "Claims Agent",
                "owner_id": "claims.analyst",
                "team": "Claims Team",
                "memory_key": item["key"],
                "memory_value": item["val"],
            },
        )
        assert res.status_code == 403

    with SessionTesting() as db:
        assert db.query(AgentMemory).filter(AgentMemory.memory_key.in_([i["key"] for i in forbidden_payloads])).count() == 0
