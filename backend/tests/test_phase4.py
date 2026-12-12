from __future__ import annotations

from datetime import date
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.claims import get_checkpoint_db_path
from app.checkpoint.badges import issue_badge
from app.database.seed import ensure_seeded
from app.database.session import get_db, get_engine, init_db
from app.main import create_app
from app.models import Agent, Claim, Customer, PaymentTransaction, Policy
from app.runner.claims_runner import recover_pending_tasks


@pytest.fixture()
def phase4_env(tmp_path: Path):
    db_file = tmp_path / "phase4_app.db"
    cp_file = tmp_path / "phase4_checkpoints.db"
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
        yield client, SessionTesting, cp_file.as_posix(), db_url

    engine.dispose()


def _create_high_value_claim(db, amount: float, suffix: str) -> Claim:
    customer = Customer(
        customer_code=f"CUST-P4-{suffix}",
        full_name=f"Approval Test Customer {suffix}",
        email=f"appr.{suffix}@synthetic.local",
        phone="+91-9000088888",
        dob=date(1988, 3, 21),
        address="200 Governance Plaza, Bengaluru",
        synthetic_aadhaar=f"TEST-AADHAAR-7777-6666-{suffix[:4].ljust(4, '0')}",
        synthetic_pan=f"TEST-PAN-APPRV{suffix[:4].ljust(4, '9')}K",
        is_synthetic=True,
        kyc_status="verified",
        risk_tier="low",
    )
    db.add(customer)
    db.flush()

    policy = Policy(
        policy_number=f"POL-P4-{suffix}",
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
        claim_number=f"CLM-P4-{suffix}",
        customer_id=customer.id,
        policy_id=policy.id,
        claim_type="health",
        incident_date=date(2026, 5, 1),
        claimed_amount=amount,
        description="Synthetic cardiac surgical claim",
        invoice_number=f"INV-P4-{suffix}",
        provider_name="Apex Synthetic Care Hospital",
        status="submitted",
        fraud_flag=False,
        fraud_score=0.08,
        is_duplicate=False,
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return claim


def _submit_and_get_approval(client: TestClient, claim_id: int) -> tuple[int, int, str]:
    sub = client.post(
        "/api/claims/submit",
        json={"claim_id": claim_id, "officer_id": "claims.analyst"},
    )
    assert sub.status_code == 202
    task_id = sub.json()["task_id"]
    thread_id = sub.json()["thread_id"]
    approvals = client.get("/api/approvals", params={"status": "pending"}).json()
    approval_id = next(a["id"] for a in approvals if a["task_id"] == task_id)
    return approval_id, task_id, thread_id


def test_workflow_pauses_and_detail_endpoint_returns_history_and_risks(phase4_env) -> None:
    client, SessionTesting, _, _ = phase4_env
    with SessionTesting() as db:
        claim = _create_high_value_claim(db, 72000.0, "DET01")

    approval_id, task_id, thread_id = _submit_and_get_approval(client, claim.id)

    detail_res = client.get(f"/api/approvals/{approval_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["approval"]["task_id"] == task_id
    assert detail["approval"]["thread_id"] == thread_id
    assert detail["approval"]["requested_amount"] == 71500.0
    assert detail["claim"]["claim_number"] == claim.claim_number
    assert detail["risk_results"]["shield_result"]["safe"] is True
    assert len(detail["history"]) == 1
    assert detail["history"][0]["decision"] == "pending"


def test_unauthorized_officer_and_agent_cannot_approve(phase4_env) -> None:
    client, SessionTesting, _, _ = phase4_env
    with SessionTesting() as db:
        claim = _create_high_value_claim(db, 60000.0, "UNAUTH1")
        claims_agent = db.query(Agent).filter(Agent.name == "Claims Agent").first()
        assert claims_agent is not None
        agent_badge = issue_badge(db, claims_agent.id)

    approval_id, _, _ = _submit_and_get_approval(client, claim.id)

    # 1. Analyst role is unauthorized to approve
    analyst_tok = client.post(
        "/api/auth/operator-token",
        json={"username": "claims.analyst"},
    ).json()["token"]
    r1 = client.post(
        f"/api/approvals/{approval_id}/approve",
        headers={"Authorization": f"Bearer {analyst_tok}"},
        json={"note": "Self-approve attempt"},
    )
    assert r1.status_code == 403

    # 2. Agent JWT badge cannot approve
    r2 = client.post(
        f"/api/approvals/{approval_id}/approve",
        headers={"Authorization": f"Bearer {agent_badge.token}"},
        json={"note": "Agent self-approval attempt"},
    )
    assert r2.status_code == 403
    assert "prohibited" in r2.json()["detail"].lower()

    # 3. LLM/Agent username cannot approve
    r3 = client.post(
        f"/api/approvals/{approval_id}/approve",
        json={"reviewer_username": "Claims Agent", "note": "LLM override"},
    )
    assert r3.status_code == 403

    # Ensure approval stayed pending and zero payments executed
    assert client.get(f"/api/approvals/{approval_id}").json()["approval"]["status"] == "pending"
    with SessionTesting() as db:
        assert db.query(PaymentTransaction).filter(PaymentTransaction.claim_id == claim.id).count() == 0


def test_authorized_officer_approves_same_thread_and_duplicate_prevented(phase4_env) -> None:
    client, SessionTesting, _, _ = phase4_env
    with SessionTesting() as db:
        claim = _create_high_value_claim(db, 55000.0, "AUTH01")

    approval_id, task_id, thread_id = _submit_and_get_approval(client, claim.id)

    admin_tok = client.post(
        "/api/auth/operator-token",
        json={"username": "control.admin"},
    ).json()["token"]

    res = client.post(
        f"/api/approvals/{approval_id}/approve",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"note": "Approved after invoice audit"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["approval"]["status"] == "approved"
    assert body["approval"]["officer_id"] == "control.admin"
    assert body["task"]["thread_id"] == thread_id
    assert body["task"]["status"] == "completed"
    assert body["task"]["result"]["claim_status"] == "paid"

    detail = client.get(f"/api/approvals/{approval_id}").json()
    assert [h["decision"] for h in detail["history"]] == ["pending", "approved"]
    assert detail["history"][1]["officer_id"] == "control.admin"
    assert detail["history"][1]["task_id"] == task_id
    assert detail["history"][1]["thread_id"] == thread_id

    # Duplicate approve must return 409 and not duplicate payment
    dup = client.post(
        f"/api/approvals/{approval_id}/approve",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"note": "Duplicate click"},
    )
    assert dup.status_code == 409
    with SessionTesting() as db:
        assert db.query(PaymentTransaction).filter(PaymentTransaction.claim_id == claim.id).count() == 1


def test_rejection_and_cancellation_prevent_payment(phase4_env) -> None:
    client, SessionTesting, _, _ = phase4_env
    with SessionTesting() as db:
        c_rej_id = _create_high_value_claim(db, 48000.0, "REJ02").id
        c_can_id = _create_high_value_claim(db, 49000.0, "CAN01").id

    rej_appr_id, _, _ = _submit_and_get_approval(client, c_rej_id)
    can_appr_id, _, _ = _submit_and_get_approval(client, c_can_id)

    # Fraud reviewer is authorized to reject
    rej_res = client.post(
        f"/api/approvals/{rej_appr_id}/reject",
        json={"reviewer_username": "fraud.reviewer", "note": "Provider mismatch"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["approval"]["status"] == "rejected"
    assert rej_res.json()["task"]["status"] == "completed"
    assert rej_res.json()["task"]["result"]["claim_status"] == "rejected"

    # Admin cancels second request
    can_res = client.post(
        f"/api/approvals/{can_appr_id}/cancel",
        json={"reviewer_username": "control.admin", "note": "Withdrawn by claimant"},
    )
    assert can_res.status_code == 200
    assert can_res.json()["approval"]["status"] == "cancelled"
    assert can_res.json()["task"]["status"] == "cancelled"
    assert can_res.json()["task"]["result"]["claim_status"] == "cancelled"

    with SessionTesting() as db:
        assert db.query(PaymentTransaction).filter(PaymentTransaction.claim_id == c_rej_id).count() == 0
        assert db.query(PaymentTransaction).filter(PaymentTransaction.claim_id == c_can_id).count() == 0


def test_server_restart_preserves_pending_approval_and_allows_resume(phase4_env) -> None:
    client, SessionTesting, cp_path, db_url = phase4_env
    with SessionTesting() as db:
        claim = _create_high_value_claim(db, 95000.0, "RST01")

    approval_id, task_id, thread_id = _submit_and_get_approval(client, claim.id)

    # Simulate fresh engine/app restart pointing to same SQLite DB & checkpoint DB
    restarted_engine = get_engine(database_url=db_url)
    RestartedSession = sessionmaker(autocommit=False, autoflush=False, bind=restarted_engine, future=True)

    try:
        rec = recover_pending_tasks(session_factory=RestartedSession, checkpoint_db_path=cp_path)
        assert rec["waiting_approval_preserved"] >= 1

        def override_restarted_db():
            db = RestartedSession()
            try:
                yield db
            finally:
                db.close()

        restarted_app = create_app()
        restarted_app.dependency_overrides[get_db] = override_restarted_db
        restarted_app.dependency_overrides[get_checkpoint_db_path] = lambda: cp_path

        with TestClient(restarted_app) as new_client:
            pending_detail = new_client.get(f"/api/approvals/{approval_id}").json()
            assert pending_detail["approval"]["status"] == "pending"
            assert pending_detail["task"]["status"] == "waiting_approval"

            approve_res = new_client.post(
                f"/api/approvals/{approval_id}/approve",
                json={"reviewer_username": "control.admin", "note": "Approved post-restart"},
            )
            assert approve_res.status_code == 200
            assert approve_res.json()["task"]["thread_id"] == thread_id
            assert approve_res.json()["task"]["id"] == task_id
            assert approve_res.json()["task"]["status"] == "completed"
    finally:
        restarted_engine.dispose()
