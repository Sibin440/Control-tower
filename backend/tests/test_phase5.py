from __future__ import annotations

from datetime import date
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.claims import get_checkpoint_db_path
from app.checkpoint.badges import issue_badge
from app.checkpoint.service import checkpoint_service
from app.database.seed import ensure_seeded
from app.database.session import get_db, get_engine, init_db
from app.main import create_app
from app.models import Agent, Claim, Customer, PaymentTransaction, Policy, WatchlistRecord
from app.models.governance import AuditLog
from app.schemas.subgraphs import (
    FraudSubgraphOutput,
    KYCSubgraphOutput,
    generate_valid_synthetic_aadhaar,
)


@pytest.fixture()
def phase5_env(tmp_path: Path):
    db_file = tmp_path / "phase5_app.db"
    cp_file = tmp_path / "phase5_checkpoints.db"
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
        yield client, SessionTesting, cp_file.as_posix()

    engine.dispose()


def test_claims_agent_calls_fraud_agent_through_checkpoint_and_validates_output(phase5_env) -> None:
    client, SessionTesting, cp_path = phase5_env
    with SessionTesting() as db:
        claims_agent = db.query(Agent).filter(Agent.name == "Claims Agent").first()
        dup_claim = db.query(Claim).filter(Claim.is_duplicate.is_(True)).first()
        assert claims_agent is not None and dup_claim is not None
        claims_badge = issue_badge(db, claims_agent.id)

        # Attempt passing PII inside claim_summary; Checkpoint & Fraud subgraph must strip it
        res = checkpoint_service.authorize_and_execute(
            db=db,
            token=claims_badge.token,
            tool_name="agent.invoke_fraud",
            params={
                "claim_id": dup_claim.id,
                "claim_summary": {
                    "claim_id": dup_claim.id,
                    "claimed_amount": dup_claim.claimed_amount,
                    "invoice_number": dup_claim.invoice_number,
                    "provider_name": dup_claim.provider_name,
                    "full_name": "SHOULD_BE_STRIPPED",
                    "synthetic_aadhaar": "TEST-AADHAAR-LEAK-CHECK",
                },
                "parent_thread_id": "test-p5-fraud",
                "_checkpoint_db_path": cp_path,
            },
        )
        assert res.allowed is True
        assert res.data is not None
        validated = FraudSubgraphOutput.model_validate(res.data)
        assert validated.fraud_alert is True
        assert validated.duplicate_bill_detected is True
        assert validated.alert_id is not None
        assert validated.shield_validated is True
        assert "SHOULD_BE_STRIPPED" not in str(res.data)
        assert "TEST-AADHAAR-LEAK-CHECK" not in str(res.data)

        inter_agent_logs = (
            db.query(AuditLog)
            .filter(AuditLog.action == "inter_agent:Fraud Check Agent")
            .count()
        )
        assert inter_agent_logs >= 1


def test_fraud_agent_cannot_request_payment_or_access_identity_data(phase5_env) -> None:
    _, SessionTesting, _ = phase5_env
    with SessionTesting() as db:
        fraud_agent = db.query(Agent).filter(Agent.name == "Fraud Check Agent").first()
        claim = db.query(Claim).first()
        customer = db.query(Customer).first()
        assert fraud_agent is not None and claim is not None and customer is not None
        fraud_badge = issue_badge(db, fraud_agent.id)

        # Cannot request payment
        pay_res = checkpoint_service.authorize_and_execute(
            db=db,
            token=fraud_badge.token,
            tool_name="payment.request",
            params={"claim_id": claim.id, "policy_id": claim.policy_id, "amount": 1000.0},
        )
        assert pay_res.decision == "DENY"
        assert pay_res.allowed is False
        assert db.query(PaymentTransaction).count() == 0

        # Cannot read KYC identity
        kyc_res = checkpoint_service.authorize_and_execute(
            db=db,
            token=fraud_badge.token,
            tool_name="kyc.read_masked",
            params={"customer_id": customer.id},
        )
        assert kyc_res.decision == "DENY"
        assert kyc_res.allowed is False

        # Can read summary claims only (description masked, no Aadhaar/PAN)
        summary_res = checkpoint_service.authorize_and_execute(
            db=db,
            token=fraud_badge.token,
            tool_name="claims.read",
            params={"claim_id": claim.id},
        )
        assert summary_res.allowed is True
        row = summary_res.data["claims"][0]
        assert row["description"] == "[MASKED_BY_CHECKPOINT]"
        assert "synthetic_aadhaar" not in row
        assert "synthetic_pan" not in row


def test_kyc_identifiers_masked_and_invalid_identifiers_flagged(phase5_env) -> None:
    client, SessionTesting, _ = phase5_env
    with SessionTesting() as db:
        clean_cust = Customer(
            customer_code="CUST-P5-CLEAN",
            full_name="Ananya Rao",
            email="ananya.p5@synthetic.local",
            phone="+91-9000011111",
            dob=date(1992, 8, 14),
            address="10 MG Road, Bengaluru",
            synthetic_aadhaar=generate_valid_synthetic_aadhaar("54321987654"),
            synthetic_pan="TEST-PAN-ABCDE1234F",
            is_synthetic=True,
            kyc_status="verified",
            risk_tier="low",
        )
        db.add(clean_cust)
        db.commit()
        db.refresh(clean_cust)
        cust_id = clean_cust.id
        valid_aadhaar = clean_cust.synthetic_aadhaar
        valid_pan = clean_cust.synthetic_pan

    # 1. Valid submission -> masked output, passes checksum & format
    ok_res = client.post(
        "/api/kyc/validate",
        json={
            "customer_id": cust_id,
            "submitted_name": "Ananya Rao",
            "submitted_dob": "1992-08-14",
            "submitted_aadhaar": valid_aadhaar,
            "submitted_pan": valid_pan,
        },
    )
    assert ok_res.status_code == 200
    ok_kyc = KYCSubgraphOutput.model_validate(ok_res.json()["kyc_result"])
    assert ok_kyc.aadhaar_valid is True
    assert ok_kyc.pan_valid is True
    assert ok_kyc.name_match is True
    assert ok_kyc.dob_match is True
    assert ok_kyc.high_risk is False
    assert ok_kyc.masked_customer["synthetic_aadhaar"].startswith("MASKED-****-")
    assert valid_aadhaar not in str(ok_kyc.masked_customer)
    assert valid_pan not in str(ok_kyc.masked_customer)

    # 2. Invalid Verhoeff Aadhaar & invalid PAN -> flagged + human review required
    bad_res = client.post(
        "/api/kyc/validate",
        json={
            "customer_id": cust_id,
            "submitted_name": "Different Person",
            "submitted_dob": "1999-01-01",
            "submitted_aadhaar": "TEST-AADHAAR-2345-6789-0123",
            "submitted_pan": "BADPAN123",
        },
    )
    assert bad_res.status_code == 200
    bad_kyc = KYCSubgraphOutput.model_validate(bad_res.json()["kyc_result"])
    assert bad_kyc.aadhaar_valid is False
    assert bad_kyc.pan_valid is False
    assert bad_kyc.name_match is False
    assert bad_kyc.dob_match is False
    assert bad_kyc.high_risk is True
    assert bad_kyc.requires_human_review is True


def test_watchlist_match_requires_human_review(phase5_env) -> None:
    client, SessionTesting, _ = phase5_env
    with SessionTesting() as db:
        # First synthetic customer mirrors WL-SYN-0001 in seed.py
        wl_entry = db.query(WatchlistRecord).first()
        assert wl_entry is not None
        wl_customer = (
            db.query(Customer)
            .filter(Customer.synthetic_pan == wl_entry.synthetic_pan)
            .first()
        )
        assert wl_customer is not None
        cust_id = wl_customer.id

    res = client.post("/api/kyc/validate", json={"customer_id": cust_id})
    assert res.status_code == 200
    body = res.json()
    kyc = KYCSubgraphOutput.model_validate(body["kyc_result"])
    assert kyc.watchlist_hit is True
    assert kyc.high_risk is True
    assert kyc.requires_human_review is True
    assert body["task"]["status"] == "waiting_approval"

    execs_res = client.get("/api/workflows/executions")
    assert execs_res.status_code == 200
    assert any(e["action"] == "inter_agent:KYC Agent" for e in execs_res.json())
