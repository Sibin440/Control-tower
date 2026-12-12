from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.claims import get_checkpoint_db_path
from app.database.seed import ensure_seeded
from app.database.session import get_db, get_engine, init_db
from app.main import create_app
from app.schemas.subgraphs import generate_valid_synthetic_aadhaar


@pytest.fixture()
def loan_portal_env(tmp_path: Path):
    db_file = tmp_path / "loan_portal_app.db"
    cp_file = tmp_path / "loan_portal_cp.db"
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


def _login(client: TestClient, username: str) -> str:
    res = client.post(
        "/api/auth/login",
        json={"username": username, "password": "demo-password"},
    )
    assert res.status_code == 200
    return res.json()["token"]


def test_clean_application_agent_approves(loan_portal_env) -> None:
    """When all documents & bank policies match, Loan Agent can approve directly."""
    client, _ = loan_portal_env
    applicant_token = _login(client, "loan.applicant")
    agent_token = _login(client, "loan.agent")
    aadhaar = generate_valid_synthetic_aadhaar("54321987654")

    res = client.post(
        "/api/loans/apply",
        headers={"Authorization": f"Bearer {applicant_token}"},
        data={
            "applicant_name": "Ananya Rao",
            "pan_number": "TEST-PAN-ABCDE1234F",
            "aadhaar_number": aadhaar,
            "monthly_income": "90000",
            "existing_emi": "5000",
            "requested_amount": "75000",
            "tenure_months": "24",
            "submitted_documents": "PAN,Aadhaar,Salary Slip,Bank Statement",
            "document_text": "Applicant: Ananya Rao | PAN: TEST-PAN-ABCDE1234F | Monthly Salary: INR 90000",
            "workflow_mode": "two_tier",
        },
        files={
            "pan_file": ("pan.txt", b"Applicant: Ananya Rao\nPAN: TEST-PAN-ABCDE1234F", "text/plain"),
            "salary_file": ("salary.txt", b"Applicant: Ananya Rao\nMonthly Salary: INR 90000", "text/plain"),
        },
    )
    assert res.status_code == 202
    app_id = res.json()["application_id"]

    detail = client.get(f"/api/loans/{app_id}").json()
    assert detail["status"] == "pending_agent_review"
    assert detail["applicant_username"] == "loan.applicant"
    assert detail["verification_report"]["all_requirements_met"] is True
    assert detail["verification_report"]["recommended_agent_action"] == "approve"

    # Applicant cannot approve own loan
    forbid = client.post(
        f"/api/loans/{app_id}/agent-decision",
        headers={"Authorization": f"Bearer {applicant_token}"},
        json={"decision": "approved", "note": "self-approve"},
    )
    assert forbid.status_code == 403

    # Loan Agent approves
    approved = client.post(
        f"/api/loans/{app_id}/agent-decision",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"decision": "approved", "note": "Verified all OCR documents."},
    )
    assert approved.status_code == 200
    body = approved.json()
    assert body["status"] == "approved"
    assert body["agent_decision"] == "approved"
    assert body["agent_reviewer"] == "loan.agent"
    assert body["decision_result"]["sanction_reference"].startswith("SIM-LOAN-")


def test_invalid_aadhaar_or_name_spelling_mismatch_blocks_application(loan_portal_env) -> None:
    """Applicant cannot apply if Aadhaar is not 12 digits or name spelling differs across documents."""
    client, SessionTesting = loan_portal_env
    applicant_token = _login(client, "loan.applicant")
    aadhaar = generate_valid_synthetic_aadhaar("54321987654")

    # 1. Aadhaar with 10 digits instead of 12 -> blocked
    bad_aadhaar_res = client.post(
        "/api/loans/apply",
        headers={"Authorization": f"Bearer {applicant_token}"},
        json={
            "applicant_name": "Ananya Rao",
            "pan_number": "TEST-PAN-ABCDE1234F",
            "aadhaar_number": "TEST-AADHAAR-1234567890",
            "monthly_income": 90000.0,
            "requested_amount": 75000.0,
            "workflow_mode": "two_tier",
        },
    )
    assert bad_aadhaar_res.status_code == 400
    assert "12 digits" in bad_aadhaar_res.json()["detail"]

    # 2. 1-letter name spelling difference between PAN and Aadhaar document -> blocked
    bad_name_res = client.post(
        "/api/loans/apply",
        headers={"Authorization": f"Bearer {applicant_token}"},
        data={
            "applicant_name": "Ananya Rao",
            "pan_number": "TEST-PAN-ABCDE1234F",
            "aadhaar_number": aadhaar,
            "monthly_income": "90000",
            "requested_amount": "75000",
            "workflow_mode": "two_tier",
        },
        files={
            "pan_file": ("pan.txt", b"Applicant: Ananya Rao\nPAN: TEST-PAN-ABCDE1234F", "text/plain"),
            "aadhaar_file": ("aadhaar.txt", f"Applicant: Ananya Raa\nAadhaar: {aadhaar}".encode(), "text/plain"),
        },
    )
    assert bad_name_res.status_code == 400
    assert "spelling" in bad_name_res.json()["detail"].lower()

    # Verify zero applications were created
    with SessionTesting() as db:
        from app.models.loan import LoanApplication
        assert db.query(LoanApplication).count() == 0


def test_mismatch_and_policy_violation_agent_escalates_to_manager(loan_portal_env) -> None:
    """
    Valid 12-digit Aadhaar + identical name spelling passes submission gate,
    then missing doc / income discrepancy / policy violation blocks agent approval,
    agent rejects & forwards to Bank Manager, and Manager issues final decision.
    """
    client, _ = loan_portal_env
    applicant_token = _login(client, "loan.applicant")
    agent_token = _login(client, "loan.agent")
    manager_token = _login(client, "bank.manager")
    aadhaar = generate_valid_synthetic_aadhaar("77777666661")

    res = client.post(
        "/api/loans/apply",
        headers={"Authorization": f"Bearer {applicant_token}"},
        json={
            "applicant_name": "Rohan Verma",
            "pan_number": "TEST-PAN-ROHAN5678K",
            "aadhaar_number": aadhaar,
            "monthly_income": 90000.0,
            "existing_emi": 10000.0,
            "requested_amount": 250000.0,  # exceeds standard 100,000 policy limit
            "tenure_months": 24,
            "submitted_documents": ["PAN", "Aadhaar", "Salary Slip"],  # missing Bank Statement
            "document_text": "Applicant: Rohan Verma | PAN: TEST-PAN-ROHAN5678K | Monthly Salary: INR 25000",
            "workflow_mode": "two_tier",
        },
    )
    assert res.status_code == 202
    app_id = res.json()["application_id"]

    detail = client.get(f"/api/loans/{app_id}").json()
    assert detail["status"] == "pending_agent_review"
    report = detail["verification_report"]
    assert report["all_requirements_met"] is False
    assert len(report["mismatches"]) > 0
    assert len(report["missing_information"]) > 0
    assert len(report["policy_violations"]) > 0

    # Agent cannot directly approve when issues exist
    bad_approve = client.post(
        f"/api/loans/{app_id}/agent-decision",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"decision": "approved", "note": "Trying to bypass"},
    )
    assert bad_approve.status_code == 400

    # Agent rejects at their level and forwards to Bank Manager
    escalate = client.post(
        f"/api/loans/{app_id}/agent-decision",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={
            "decision": "reject_and_escalate",
            "note": "OCR PAN/name mismatch and missing Bank Statement; forwarded for Manager audit.",
        },
    )
    assert escalate.status_code == 200
    assert escalate.json()["status"] == "escalated_to_manager"
    assert escalate.json()["agent_decision"] == "rejected_forwarded"

    # Loan Agent cannot make Bank Manager final decision
    agent_mgr_attempt = client.post(
        f"/api/loans/{app_id}/manager-decision",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"decision": "approved", "note": "Unauthorized"},
    )
    assert agent_mgr_attempt.status_code == 403

    # Bank Manager performs final audit and approves (or rejects)
    mgr_res = client.post(
        f"/api/loans/{app_id}/manager-decision",
        headers={"Authorization": f"Bearer {manager_token}"},
        json={
            "decision": "rejected",
            "note": "Manager audit confirmed document mismatch and missing Bank Statement.",
        },
    )
    assert mgr_res.status_code == 200
    final = mgr_res.json()
    assert final["status"] == "rejected"
    assert final["manager_decision"] == "rejected"
    assert final["manager_reviewer"] == "bank.manager"

    # Verify complete 6-agent + human decision history and rejection attribution
    history_agent_ids = [entry["agent_id"] for entry in final["decision_history"]]
    for expected_id in ("AGT-004", "AGT-002", "AGT-005", "AGT-003", "AGT-006", "AGT-001", "USR-loan.agent", "USR-bank.manager"):
        assert expected_id in history_agent_ids
    attribution = final["rejection_attribution"]
    assert attribution is not None
    assert attribution["is_rejected_or_flagged"] is True
    assert attribution["responsible_agent_id"] == "USR-bank.manager"
    assert "bank.manager" in attribution["responsible_agent_name"]
    assert len(attribution["failed_validation_conditions"]) >= 1
    assert attribution["remarks"] == "Manager audit confirmed document mismatch and missing Bank Statement."

    report_res = client.get(f"/api/loans/{app_id}/report")
    assert report_res.status_code == 200
    actions = [e["action"] for e in report_res.json()["audit_trail"]]
    assert "loan.agent_rejected_escalated" in actions
    assert "loan.manager_final_rejected" in actions

    # Check SSE stream snapshot endpoint
    sse_res = client.get("/api/loans/stream", params={"once": "true"})
    assert sse_res.status_code == 200
    assert "event: loan_update" in sse_res.text


def test_extract_and_validate_autofills_and_flags_issues(loan_portal_env) -> None:
    """OCR extract-and-validate auto-populates applicant fields and flags mismatches/invalid Aadhaar."""
    client, _ = loan_portal_env
    aadhaar = generate_valid_synthetic_aadhaar("54321987654")

    # 1. Clean uploaded Aadhaar + PAN + Salary Slip auto-extracts all fields
    ok_res = client.post(
        "/api/loans/extract-and-validate",
        data={"requested_amount": "75000", "tenure_months": "24"},
        files={
            "aadhaar_file": ("aadhaar.txt", f"Applicant: Ananya Rao\nAadhaar: {aadhaar}".encode(), "text/plain"),
            "pan_file": ("pan.txt", b"Applicant: Ananya Rao\nPAN: TEST-PAN-ABCDE1234F", "text/plain"),
            "salary_file": ("salary.txt", b"Applicant: Ananya Rao\nMonthly Salary: INR 85000\nBank: HDFC Desk", "text/plain"),
        },
    )
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["extracted_fields"]["applicant_name"] == "Ananya Rao"
    assert body["extracted_fields"]["pan_number"] == "TEST-PAN-ABCDE1234F"
    assert len(body["extracted_fields"]["aadhaar_number"]) == 12
    assert body["extracted_fields"]["monthly_income"] == 85000.0
    assert body["validation"]["valid_for_submission"] is True
    assert "Missing required document: Bank Statement." in body["validation"]["missing_information"]

    # 2. Non-digit Aadhaar (e.g. mom909009090) and name spelling mismatch -> blocked
    bad_res = client.post(
        "/api/loans/extract-and-validate",
        data={
            "applicant_name": "Ananya Rao",
            "aadhaar_number": "mom909009090",
            "requested_amount": "75000",
        },
        files={
            "pan_file": ("pan.txt", b"Applicant: Ananya Raa\nPAN: TEST-PAN-ABCDE1234F", "text/plain"),
        },
    )
    assert bad_res.status_code == 200
    bad = bad_res.json()["validation"]
    assert bad["valid_for_submission"] is False
    assert any("12 digits" in msg for msg in bad["invalid_documents"])
    assert any("spelling" in msg.lower() for msg in bad["mismatches"])
