from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from app.database.seed import ensure_seeded
from app.database.session import get_db, get_engine, init_db
from app.main import create_app
from app.models import Claim, Customer, Policy, WatchlistRecord

REQUIRED_TABLES = {
    "users",
    "agents",
    "customers",
    "policies",
    "claims",
    "tasks",
    "approvals",
    "agent_memory",
    "audit_logs",
    "revoked_badges",
    "payment_transactions",
    "watchlist_records",
}


@pytest.fixture()
def isolated_client(tmp_path: Path):
    db_file = tmp_path / "phase1_test.db"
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

    with TestClient(app) as client:
        yield client, engine

    engine.dispose()


def test_all_required_tables_exist(isolated_client) -> None:
    _, engine = isolated_client
    table_names = set(inspect(engine).get_table_names())
    assert REQUIRED_TABLES.issubset(table_names)


def test_three_default_agents_registered_with_workflows_and_scopes(isolated_client) -> None:
    client, _ = isolated_client
    response = client.get("/api/agents")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 6

    by_name = {item["name"]: item for item in data["items"]}
    assert {
        "Claims Agent",
        "KYC Agent",
        "Fraud Check Agent",
        "Document Verification Agent",
        "Financial Assessment Agent",
        "Loan Eligibility Agent",
    }.issubset(set(by_name.keys()))

    assert by_name["Claims Agent"]["owner"] == "Claims Team"
    assert by_name["Claims Agent"]["workflow_type"] == "claims"
    assert by_name["Claims Agent"]["workflow_id"] == "claims_workflow_v1"
    assert set(by_name["Claims Agent"]["scopes"]) == {
        "claims:read",
        "policy:read",
        "fraud:check",
        "decision:draft",
        "payment:request",
    }

    assert by_name["KYC Agent"]["owner"] == "Onboarding Team"
    assert by_name["KYC Agent"]["workflow_type"] == "kyc"
    assert by_name["KYC Agent"]["workflow_id"] == "kyc_workflow_v1"
    assert set(by_name["KYC Agent"]["scopes"]) == {
        "kyc:read:masked",
        "watchlist:read",
        "kyc:draft",
    }

    assert by_name["Fraud Check Agent"]["owner"] == "Fraud Team"
    assert by_name["Fraud Check Agent"]["workflow_type"] == "fraud"
    assert by_name["Fraud Check Agent"]["workflow_id"] == "fraud_workflow_v1"
    assert set(by_name["Fraud Check Agent"]["scopes"]) == {
        "claims:read:summary",
        "alerts:create",
    }


def test_agent_search_filter_and_register(isolated_client) -> None:
    client, _ = isolated_client

    # Search by scope
    res_scope = client.get("/api/agents", params={"q": "watchlist:read"})
    assert res_scope.status_code == 200
    assert res_scope.json()["total"] == 1
    assert res_scope.json()["items"][0]["name"] == "KYC Agent"

    # Filter by workflow_type
    res_wf = client.get("/api/agents", params={"workflow_type": "fraud"})
    assert res_wf.status_code == 200
    assert [a["name"] for a in res_wf.json()["items"]] == ["Fraud Check Agent"]

    # Register a 4th agent and retrieve it
    create_res = client.post(
        "/api/agents",
        json={
            "name": "Audit Insights Agent",
            "owner": "Governance Team",
            "description": "Summarizes Black Box audit hash chains.",
            "version": "1.1.0",
            "scopes": ["audit:read"],
            "workflow_type": "audit",
            "workflow_id": "audit_workflow_v1",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["name"] == "Audit Insights Agent"

    get_res = client.get(f"/api/agents/{created['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["workflow_id"] == "audit_workflow_v1"


def test_disabled_agents_cannot_be_selected(isolated_client) -> None:
    client, _ = isolated_client

    agents = client.get("/api/agents").json()["items"]
    fraud_agent = next(a for a in agents if a["name"] == "Fraud Check Agent")

    # Select works while active
    ok_select = client.post(f"/api/agents/{fraud_agent['id']}/select")
    assert ok_select.status_code == 200
    assert ok_select.json()["selected"] is True

    # Disable agent
    disable_res = client.patch(f"/api/agents/{fraud_agent['id']}/disable")
    assert disable_res.status_code == 200
    assert disable_res.json()["status"] == "disabled"
    assert disable_res.json()["selectable"] is False

    # Selecting disabled agent must fail with 409 Conflict
    blocked_select = client.post(f"/api/agents/{fraud_agent['id']}/select")
    assert blocked_select.status_code == 409
    assert "disabled" in blocked_select.json()["detail"].lower()

    # Selectable filter excludes disabled agent
    selectable_res = client.get("/api/agents", params={"selectable_only": True})
    assert selectable_res.status_code == 200
    assert all(a["id"] != fraud_agent["id"] for a in selectable_res.json()["items"])


def test_synthetic_data_seeded_with_test_identifiers(isolated_client) -> None:
    client, engine = isolated_client

    summary_res = client.get("/api/synthetic/summary")
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["customers"] == 100
    assert summary["policies"] == 150
    assert summary["claims"] == 200
    assert summary["watchlist_records"] == 25
    assert summary["is_synthetic_only"] is True

    SessionCheck = sessionmaker(bind=engine, future=True)
    with SessionCheck() as db:
        sample_customer = db.query(Customer).first()
        assert sample_customer is not None
        assert sample_customer.is_synthetic is True
        assert sample_customer.synthetic_aadhaar.startswith("TEST-AADHAAR-")
        assert sample_customer.synthetic_pan.startswith("TEST-PAN-")

        sample_watchlist = db.query(WatchlistRecord).first()
        assert sample_watchlist is not None
        assert sample_watchlist.is_synthetic is True

        assert db.query(Policy).count() == 150
        assert db.query(Claim).count() == 200
