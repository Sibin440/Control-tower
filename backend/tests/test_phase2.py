from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TypedDict
import jwt
import pytest
from fastapi.testclient import TestClient
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import sessionmaker

from app.audit.recorder import audit_recorder
from app.checkpoint.badges import (
    BadgeExpiredError,
    BadgeMalformedError,
    BadgeRevokedError,
    BadgeUnauthorizedError,
    check_scope,
    issue_badge,
    revoke_badge,
    verify_badge,
)
from app.checkpoint.langgraph_guard import (
    checkpoint_node_execute,
    checkpoint_route_decision,
)
from app.checkpoint.service import checkpoint_service
from app.config.settings import get_settings
from app.database.seed import ensure_seeded
from app.database.session import get_db, get_engine, init_db
from app.main import create_app
from app.models import Agent, Claim, Customer, PaymentTransaction
from app.models.governance import AuditLog
from app.tools.registry import tool_registry


@pytest.fixture()
def phase2_env(tmp_path: Path):
    db_file = tmp_path / "phase2_test.db"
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
        yield client, SessionTesting

    engine.dispose()


def _get_agent_by_name(db, name: str) -> Agent:
    agent = db.query(Agent).filter(Agent.name == name).first()
    assert agent is not None
    return agent


def test_valid_badge_issue_verify_and_scope_check(phase2_env) -> None:
    client, SessionTesting = phase2_env
    with SessionTesting() as db:
        claims_agent = _get_agent_by_name(db, "Claims Agent")

    issue_res = client.post(
        "/api/badges/issue",
        json={"agent_id": claims_agent.id, "expires_in_seconds": 600},
    )
    assert issue_res.status_code == 201
    badge_data = issue_res.json()
    assert badge_data["agent_id"] == claims_agent.id
    assert badge_data["token_id"].startswith("bdg-")
    assert "claims:read" in badge_data["scopes"]

    with SessionTesting() as db:
        verified = verify_badge(db, badge_data["token"])
        assert verified.agent_id == claims_agent.id
        assert check_scope(verified, "claims:read") is True
        assert check_scope(verified, "kyc:read:masked") is False


def test_expired_revoked_malformed_and_wildcard_badges_rejected(phase2_env) -> None:
    _, SessionTesting = phase2_env
    with SessionTesting() as db:
        kyc_agent = _get_agent_by_name(db, "KYC Agent")

        # 1. Expired badge (crafted with past exp)
        past = int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp())
        expired_token = jwt.encode(
            {
                "agent_id": kyc_agent.id,
                "agent_name": kyc_agent.name,
                "scopes": ["kyc:read:masked"],
                "token_id": "bdg-expired-001",
                "issued_at": past - 60,
                "expires_at": past,
                "exp": past,
            },
            get_settings().jwt_secret,
            algorithm="HS256",
        )
        with pytest.raises(BadgeExpiredError):
            verify_badge(db, expired_token)

        # 2. Malformed badge
        with pytest.raises(BadgeMalformedError):
            verify_badge(db, "not.a.valid.jwt")

        # 3. Wildcard / master scope rejected
        future = int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp())
        wildcard_token = jwt.encode(
            {
                "agent_id": kyc_agent.id,
                "agent_name": kyc_agent.name,
                "scopes": ["*"],
                "token_id": "bdg-wildcard-001",
                "issued_at": future - 60,
                "expires_at": future,
                "exp": future,
            },
            get_settings().jwt_secret,
            algorithm="HS256",
        )
        with pytest.raises(BadgeUnauthorizedError):
            verify_badge(db, wildcard_token)

        # 4. Revoked badge rejected
        issued = issue_badge(db, kyc_agent.id)
        revoke_badge(
            db,
            token_id=issued.token_id,
            subject=f"agent:{kyc_agent.id}",
            reason="Compromised test badge",
        )
        with pytest.raises(BadgeRevokedError):
            verify_badge(db, issued.token)


def test_fraud_agent_cannot_request_payment(phase2_env) -> None:
    client, SessionTesting = phase2_env
    with SessionTesting() as db:
        fraud_agent = _get_agent_by_name(db, "Fraud Check Agent")
        claim = db.query(Claim).first()
        assert claim is not None
        fraud_badge = issue_badge(db, fraud_agent.id)

    exec_res = client.post(
        "/api/checkpoint/execute",
        json={
            "token": fraud_badge.token,
            "tool_name": "payment.request",
            "params": {"claim_id": claim.id, "policy_id": claim.policy_id, "amount": 5000.0},
        },
    )
    assert exec_res.status_code == 200
    body = exec_res.json()
    assert body["decision"] == "DENY"
    assert body["allowed"] is False

    with SessionTesting() as db:
        assert db.query(PaymentTransaction).count() == 0


def test_kyc_columns_are_masked(phase2_env) -> None:
    client, SessionTesting = phase2_env
    with SessionTesting() as db:
        kyc_agent = _get_agent_by_name(db, "KYC Agent")
        customer = db.query(Customer).first()
        assert customer is not None
        raw_aadhaar = customer.synthetic_aadhaar
        raw_pan = customer.synthetic_pan
        raw_email = customer.email
        raw_address = customer.address
        kyc_badge = issue_badge(db, kyc_agent.id)

    res = client.post(
        "/api/checkpoint/execute",
        json={
            "token": kyc_badge.token,
            "tool_name": "kyc.read_masked",
            "params": {"customer_id": customer.id},
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["decision"] == "ALLOW"
    assert body["allowed"] is True
    customers = body["data"]["customers"]
    assert len(customers) == 1
    masked_row = customers[0]

    assert masked_row["synthetic_aadhaar"] != raw_aadhaar
    assert masked_row["synthetic_aadhaar"].startswith("MASKED-****-")
    assert masked_row["synthetic_pan"] != raw_pan
    assert masked_row["synthetic_pan"].startswith("MASKED-****-")
    assert masked_row["email"] != raw_email
    assert masked_row["address"] == "[MASKED_BY_CHECKPOINT]"
    assert raw_address not in str(masked_row)


def test_payment_threshold_requires_approval_and_small_payment_allows(phase2_env) -> None:
    client, SessionTesting = phase2_env
    with SessionTesting() as db:
        claims_agent = _get_agent_by_name(db, "Claims Agent")
        claim = db.query(Claim).first()
        assert claim is not None
        claims_badge = issue_badge(db, claims_agent.id)

    # Above 25,000 INR threshold -> NEEDS_APPROVAL, no transaction recorded
    high_res = client.post(
        "/api/checkpoint/execute",
        json={
            "token": claims_badge.token,
            "tool_name": "payment.request",
            "params": {"claim_id": claim.id, "policy_id": claim.policy_id, "amount": 50000.0},
        },
    )
    assert high_res.status_code == 200
    high_body = high_res.json()
    assert high_body["decision"] == "NEEDS_APPROVAL"
    assert high_body["allowed"] is False
    assert high_body["requires_approval"] is True

    with SessionTesting() as db:
        assert db.query(PaymentTransaction).count() == 0

    # Within <= 25,000 INR threshold -> ALLOW, simulated transaction created
    low_res = client.post(
        "/api/checkpoint/execute",
        json={
            "token": claims_badge.token,
            "tool_name": "payment.request",
            "params": {"claim_id": claim.id, "policy_id": claim.policy_id, "amount": 12000.0},
        },
    )
    assert low_res.status_code == 200
    low_body = low_res.json()
    assert low_body["decision"] == "ALLOW"
    assert low_body["allowed"] is True
    assert low_body["data"]["is_simulated"] is True

    with SessionTesting() as db:
        assert db.query(PaymentTransaction).count() == 1


def test_all_decisions_logged_before_execution_and_hash_chain_valid(phase2_env) -> None:
    _, SessionTesting = phase2_env
    audit_count_at_handler_start: list[int] = []

    registered_policy_tool = tool_registry.get("policy.read")
    assert registered_policy_tool is not None
    original_handler = registered_policy_tool.handler

    def spy_handler(db, params, badge, decision):
        audit_count_at_handler_start.append(db.query(AuditLog).count())
        return original_handler(db, params, badge, decision)

    from app.tools.registry import RegisteredTool

    tool_registry.register(
        RegisteredTool(
            name=registered_policy_tool.name,
            description=registered_policy_tool.description,
            required_scopes=registered_policy_tool.required_scopes,
            handler=spy_handler,
        )
    )
    try:
        with SessionTesting() as db:
            claims_agent = _get_agent_by_name(db, "Claims Agent")
            badge = issue_badge(db, claims_agent.id)
            before_count = db.query(AuditLog).count()

            result = checkpoint_service.authorize_and_execute(
                db=db,
                token=badge.token,
                tool_name="policy.read",
                params={},
            )
            assert result.decision == "ALLOW"
            assert len(audit_count_at_handler_start) == 1
            # Audit entry was already committed BEFORE tool handler executed
            assert audit_count_at_handler_start[0] == before_count + 1

            valid_chain, checked = audit_recorder.verify_chain(db)
            assert valid_chain is True
            assert checked >= 1
    finally:
        tool_registry.register(registered_policy_tool)


def test_langgraph_checkpoint_guard_routes_deterministically(phase2_env) -> None:
    _, SessionTesting = phase2_env

    class GuardTestState(TypedDict, total=False):
        badge_token: str
        claim_id: int
        policy_id: int
        amount: float
        checkpoint_decision: str
        checkpoint_audit_id: int
        checkpoint_reason: str
        approval_required: bool
        tool_output: dict
        outcome: str

    with SessionTesting() as db:
        claims_agent = _get_agent_by_name(db, "Claims Agent")
        claim = db.query(Claim).first()
        assert claim is not None
        badge = issue_badge(db, claims_agent.id)

        def pay_node(state: GuardTestState) -> GuardTestState:
            update, _ = checkpoint_node_execute(
                db=db,
                state=state,
                tool_name="payment.request",
                params={
                    "claim_id": state["claim_id"],
                    "policy_id": state["policy_id"],
                    "amount": state["amount"],
                },
            )
            return update

        def allow_node(_: GuardTestState) -> GuardTestState:
            return {"outcome": "executed"}

        def approval_node(_: GuardTestState) -> GuardTestState:
            return {"outcome": "paused_for_human_approval"}

        def deny_node(_: GuardTestState) -> GuardTestState:
            return {"outcome": "blocked_by_checkpoint"}

        graph = StateGraph(GuardTestState)
        graph.add_node("pay", pay_node)
        graph.add_node("allow_end", allow_node)
        graph.add_node("approval_end", approval_node)
        graph.add_node("deny_end", deny_node)
        graph.add_edge(START, "pay")
        graph.add_conditional_edges(
            "pay",
            checkpoint_route_decision,
            {
                "allow": "allow_end",
                "needs_approval": "approval_end",
                "deny": "deny_end",
            },
        )
        graph.add_edge("allow_end", END)
        graph.add_edge("approval_end", END)
        graph.add_edge("deny_end", END)
        compiled = graph.compile()

        res_approval = compiled.invoke(
            {
                "badge_token": badge.token,
                "claim_id": claim.id,
                "policy_id": claim.policy_id,
                "amount": 75000.0,
            }
        )
        assert res_approval["checkpoint_decision"] == "NEEDS_APPROVAL"
        assert res_approval["outcome"] == "paused_for_human_approval"

        res_allow = compiled.invoke(
            {
                "badge_token": badge.token,
                "claim_id": claim.id,
                "policy_id": claim.policy_id,
                "amount": 10000.0,
            }
        )
        assert res_allow["checkpoint_decision"] == "ALLOW"
        assert res_allow["outcome"] == "executed"
