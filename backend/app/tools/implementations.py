from __future__ import annotations

from typing import Any
from uuid import uuid4
from rapidfuzz import fuzz
from sqlalchemy.orm import Session, sessionmaker

from app.audit.recorder import audit_recorder
from app.checkpoint.badges import VerifiedBadge
from app.checkpoint.langgraph_checkpointer import create_checkpointer
from app.checkpoint.masking import apply_column_masking, apply_row_filtering
from app.checkpoint.policy_engine import PolicyDecision
from app.memory.store import memory_store
from app.models.agent import Agent
from app.models.domain import Claim, Customer, Policy
from app.models.workflow import PaymentTransaction
from app.schemas.subgraphs import FraudSubgraphOutput, KYCSubgraphOutput
from app.tools.registry import RegisteredTool, tool_registry


def _claims_read_handler(
    db: Session,
    params: dict[str, Any],
    _badge: VerifiedBadge,
    decision: PolicyDecision,
) -> dict[str, Any]:
    query = db.query(Claim)
    if params.get("claim_id") is not None:
        query = query.filter(Claim.id == int(params["claim_id"]))
    elif params.get("customer_id") is not None:
        query = query.filter(Claim.customer_id == int(params["customer_id"]))
    elif params.get("status"):
        query = query.filter(Claim.status == str(params["status"]))

    rows = [
        {
            "id": c.id,
            "claim_number": c.claim_number,
            "customer_id": c.customer_id,
            "policy_id": c.policy_id,
            "claim_type": c.claim_type,
            "claimed_amount": c.claimed_amount,
            "description": c.description,
            "invoice_number": c.invoice_number,
            "provider_name": c.provider_name,
            "status": c.status,
            "fraud_flag": c.fraud_flag,
            "fraud_score": c.fraud_score,
            "is_duplicate": c.is_duplicate,
        }
        for c in query.order_by(Claim.id.asc()).limit(200).all()
    ]
    row_filtered = apply_row_filtering(rows, decision.row_filter, decision.max_rows, params)
    masked = [apply_column_masking(r, decision.masked_columns) for r in row_filtered]
    return {"claims": masked, "count": len(masked)}


def _policy_read_handler(
    db: Session,
    params: dict[str, Any],
    _badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    query = db.query(Policy)
    if params.get("policy_id") is not None:
        query = query.filter(Policy.id == int(params["policy_id"]))
    elif params.get("customer_id") is not None:
        query = query.filter(Policy.customer_id == int(params["customer_id"]))

    policies = [
        {
            "id": p.id,
            "policy_number": p.policy_number,
            "customer_id": p.customer_id,
            "policy_type": p.policy_type,
            "coverage_limit": p.coverage_limit,
            "deductible": p.deductible,
            "status": p.status,
            "start_date": p.start_date.isoformat(),
            "end_date": p.end_date.isoformat(),
        }
        for p in query.order_by(Policy.id.asc()).limit(50).all()
    ]
    return {"policies": policies, "count": len(policies)}


def _kyc_read_masked_handler(
    db: Session,
    params: dict[str, Any],
    _badge: VerifiedBadge,
    decision: PolicyDecision,
) -> dict[str, Any]:
    query = db.query(Customer)
    if params.get("customer_id") is not None:
        query = query.filter(Customer.id == int(params["customer_id"]))
    elif params.get("customer_code"):
        query = query.filter(Customer.customer_code == str(params["customer_code"]))

    customers = query.order_by(Customer.id.asc()).limit(10).all()
    rows = [
        {
            "id": c.id,
            "customer_code": c.customer_code,
            "full_name": c.full_name,
            "email": c.email,
            "phone": c.phone,
            "dob": c.dob.isoformat(),
            "address": c.address,
            "synthetic_aadhaar": c.synthetic_aadhaar,
            "synthetic_pan": c.synthetic_pan,
            "kyc_status": c.kyc_status,
            "risk_tier": c.risk_tier,
            "is_synthetic": c.is_synthetic,
        }
        for c in customers
    ]
    row_filtered = apply_row_filtering(rows, decision.row_filter, decision.max_rows, params)
    masked = [apply_column_masking(r, decision.masked_columns) for r in row_filtered]
    return {"customers": masked, "count": len(masked), "masked_columns": decision.masked_columns}


def _fraud_check_handler(
    db: Session,
    params: dict[str, Any],
    _badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    claim_id = params.get("claim_id")
    if claim_id is None:
        return {"status": "no_claim_id", "signals": []}
    target = db.query(Claim).filter(Claim.id == int(claim_id)).first()
    if target is None:
        return {"status": "not_found", "signals": []}

    signals: list[str] = []
    dup_invoices = (
        db.query(Claim)
        .filter(Claim.invoice_number == target.invoice_number, Claim.id != target.id)
        .count()
    )
    if dup_invoices > 0 or target.is_duplicate:
        signals.append("duplicate_invoice")

    policy = db.query(Policy).filter(Policy.id == target.policy_id).first()
    if policy and target.claimed_amount >= policy.coverage_limit * 0.85:
        signals.append("unusual_high_amount")

    # Fuzzy provider/description similarity check against recent claims
    other_claims = (
        db.query(Claim)
        .filter(Claim.customer_id == target.customer_id, Claim.id != target.id)
        .limit(10)
        .all()
    )
    for other in other_claims:
        if fuzz.ratio(target.description, other.description) > 90 and other.claimed_amount == target.claimed_amount:
            signals.append("repeated_similar_claim")
            break

    return {
        "claim_id": target.id,
        "claim_number": target.claim_number,
        "fraud_score": target.fraud_score,
        "fraud_flag": target.fraud_flag or bool(signals),
        "signals": signals,
    }


def _alerts_create_handler(
    db: Session,
    params: dict[str, Any],
    _badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    claim_id = params.get("claim_id")
    severity = str(params.get("severity", "medium"))
    reason = str(params.get("reason", "Automated fraud signal raised"))
    if claim_id is not None:
        claim = db.query(Claim).filter(Claim.id == int(claim_id)).first()
        if claim is not None:
            claim.fraud_flag = True
            claim.fraud_score = max(claim.fraud_score, 0.85)
            db.commit()
    return {
        "alert_id": f"ALT-{uuid4().hex[:8].upper()}",
        "claim_id": claim_id,
        "severity": severity,
        "reason": reason,
        "created": True,
    }


def _payment_request_handler(
    db: Session,
    params: dict[str, Any],
    _badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    claim_id = int(params["claim_id"])
    policy_id = int(params["policy_id"])
    amount = float(params["amount"])
    approved_by_user_id = (
        int(params["approved_by_user_id"])
        if params.get("approved_by_user_id") is not None
        else None
    )

    existing = (
        db.query(PaymentTransaction)
        .filter(PaymentTransaction.claim_id == claim_id)
        .first()
    )
    if existing is not None:
        return {
            "tx_reference": existing.tx_reference,
            "claim_id": existing.claim_id,
            "amount": existing.amount,
            "currency": existing.currency,
            "status": existing.status,
            "is_simulated": True,
            "idempotent_replay": True,
        }

    tx = PaymentTransaction(
        tx_reference=f"SIM-PAY-{uuid4().hex[:10].upper()}",
        claim_id=claim_id,
        policy_id=policy_id,
        amount=amount,
        currency="INR",
        status="simulated_completed",
        is_simulated=True,
        approved_by_user_id=approved_by_user_id,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return {
        "tx_reference": tx.tx_reference,
        "claim_id": tx.claim_id,
        "amount": tx.amount,
        "currency": tx.currency,
        "status": tx.status,
        "is_simulated": True,
        "idempotent_replay": False,
    }


def _memory_read_handler(
    db: Session,
    params: dict[str, Any],
    badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    owner_id = str(params.get("owner_id") or "system")
    team = str(params.get("team") or "Claims Team")
    return memory_store.read(
        db=db,
        owner_id=owner_id,
        team=team,
        agent_id=badge.agent_id,
        memory_id=params.get("memory_id"),
        key=params.get("memory_key"),
        namespace=params.get("namespace"),
    )


def _memory_write_handler(
    db: Session,
    params: dict[str, Any],
    badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    owner_id = str(params.get("owner_id") or "system")
    team = str(params.get("team") or "Claims Team")
    key = str(params["memory_key"])
    value = dict(params.get("memory_value", {}))
    ttl_seconds = int(params["ttl_seconds"]) if params.get("ttl_seconds") is not None else None
    source_task_id = int(params["source_task_id"]) if params.get("source_task_id") is not None else None
    res = memory_store.write(
        db=db,
        owner_id=owner_id,
        team=team,
        agent_id=badge.agent_id,
        key=key,
        value=value,
        namespace=params.get("namespace"),
        sensitivity=str(params.get("sensitivity") or "internal"),
        source_task_id=source_task_id,
        ttl_seconds=ttl_seconds,
    )
    return {**res, "stored": True}


def _memory_search_handler(
    db: Session,
    params: dict[str, Any],
    badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    owner_id = str(params.get("owner_id") or "system")
    team = str(params.get("team") or "Claims Team")
    return memory_store.search(
        db=db,
        owner_id=owner_id,
        team=team,
        agent_id=badge.agent_id,
        query_text=str(params.get("query") or ""),
        namespace=params.get("namespace"),
        limit=int(params.get("limit") or 20),
    )


def _memory_update_handler(
    db: Session,
    params: dict[str, Any],
    badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    owner_id = str(params.get("owner_id") or "system")
    team = str(params.get("team") or "Claims Team")
    return memory_store.update(
        db=db,
        memory_id=str(params["memory_id"]),
        owner_id=owner_id,
        team=team,
        agent_id=badge.agent_id,
        value=dict(params.get("memory_value", {})),
    )


def _memory_expire_handler(
    db: Session,
    params: dict[str, Any],
    badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    owner_id = str(params.get("owner_id") or "system")
    team = str(params.get("team") or "Claims Team")
    return memory_store.expire(
        db=db,
        memory_id=str(params["memory_id"]),
        owner_id=owner_id,
        team=team,
        agent_id=badge.agent_id,
    )


def _invoke_fraud_subgraph_handler(
    db: Session,
    params: dict[str, Any],
    badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    from app.graphs.fraud_graph import PII_FORBIDDEN_KEYS, build_fraud_graph

    fraud_agent = db.query(Agent).filter(Agent.name == "Fraud Check Agent").first()
    if fraud_agent is None or fraud_agent.status != "active":
        raise ValueError("Fraud Check Agent is disabled and cannot be invoked.")

    claim_id = int(params["claim_id"])
    raw_summary = dict(params.get("claim_summary") or {})
    # Pass ONLY minimum non-PII summary fields
    minimal_summary = {
        k: v for k, v in raw_summary.items() if k not in PII_FORBIDDEN_KEYS
    }
    minimal_summary["claim_id"] = claim_id

    parent_thread = str(params.get("parent_thread_id") or f"adhoc-{uuid4().hex[:8]}")
    sub_thread = f"{parent_thread}:fraud:{uuid4().hex[:6]}"
    cp_path = params.get("_checkpoint_db_path")
    factory = sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind(), future=True)

    saver, conn = create_checkpointer(cp_path)
    try:
        graph = build_fraud_graph(saver, factory)
        out = graph.invoke(
            {
                "task_id": params.get("task_id"),
                "thread_id": sub_thread,
                "caller_agent": badge.agent_name,
                "claim_id": claim_id,
                "claim_summary": minimal_summary,
                "errors": [],
                "audit_event_ids": [],
            },
            config={"configurable": {"thread_id": sub_thread}},
        )
    finally:
        conn.close()

    validated = FraudSubgraphOutput.model_validate(out["fraud_summary"])
    comm_audit = audit_recorder.record(
        db=db,
        actor_type="inter_agent",
        actor_id=badge.agent_name,
        action="inter_agent:Fraud Check Agent",
        resource_type="subgraph",
        resource_id=fraud_agent.workflow_id,
        decision="ALLOW",
        task_id=params.get("task_id"),
        thread_id=params.get("parent_thread_id"),
        agent_id=badge.agent_name,
        node_name="call_fraud",
        event_type="agent_communication",
        reason=f"Claims Agent delegated fraud scoring on sub-thread {sub_thread}",
        details={
            "target_agent": fraud_agent.name,
            "sub_thread_id": sub_thread,
            "claim_id": claim_id,
            "fraud_alert": validated.fraud_alert,
            "fraud_score": validated.fraud_score,
        },
    )
    result = validated.model_dump()
    result["sub_thread_id"] = sub_thread
    result["inter_agent_audit_id"] = comm_audit.id
    return result


def _invoke_kyc_subgraph_handler(
    db: Session,
    params: dict[str, Any],
    badge: VerifiedBadge,
    _decision: PolicyDecision,
) -> dict[str, Any]:
    from app.graphs.kyc_graph import build_kyc_graph

    kyc_agent = db.query(Agent).filter(Agent.name == "KYC Agent").first()
    if kyc_agent is None or kyc_agent.status != "active":
        raise ValueError("KYC Agent is disabled and cannot be invoked.")

    customer_id = int(params["customer_id"])
    parent_thread = str(params.get("parent_thread_id") or f"adhoc-{uuid4().hex[:8]}")
    sub_thread = f"{parent_thread}:kyc:{uuid4().hex[:6]}"
    cp_path = params.get("_checkpoint_db_path")
    factory = sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind(), future=True)

    saver, conn = create_checkpointer(cp_path)
    try:
        graph = build_kyc_graph(saver, factory)
        out = graph.invoke(
            {
                "task_id": params.get("task_id"),
                "thread_id": sub_thread,
                "customer_id": customer_id,
                "submitted_name": params.get("submitted_name"),
                "submitted_dob": params.get("submitted_dob"),
                "submitted_aadhaar": params.get("submitted_aadhaar"),
                "submitted_pan": params.get("submitted_pan"),
                "document_text": str(params.get("document_text") or ""),
                "audit_event_ids": [],
            },
            config={"configurable": {"thread_id": sub_thread}},
        )
    finally:
        conn.close()

    validated = KYCSubgraphOutput.model_validate(out["kyc_summary"])
    comm_audit = audit_recorder.record(
        db=db,
        actor_type="inter_agent",
        actor_id=badge.agent_name,
        action="inter_agent:KYC Agent",
        resource_type="subgraph",
        resource_id=kyc_agent.workflow_id,
        decision="ALLOW",
        task_id=params.get("task_id"),
        thread_id=params.get("parent_thread_id"),
        agent_id=badge.agent_name,
        node_name="call_kyc",
        event_type="agent_communication",
        reason=f"Claims Agent delegated masked KYC screening on sub-thread {sub_thread}",
        details={
            "target_agent": kyc_agent.name,
            "sub_thread_id": sub_thread,
            "customer_id": customer_id,
            "high_risk": validated.high_risk,
            "risk_level": validated.risk_level,
        },
    )
    result = validated.model_dump()
    result["sub_thread_id"] = sub_thread
    result["inter_agent_audit_id"] = comm_audit.id
    return result


def register_default_tools() -> None:
    """Register the eight mandatory Control Tower tools."""
    specs = [
        RegisteredTool(
            name="claims.read",
            description="Read synthetic claim records with row-level filtering and column masking.",
            required_scopes=["claims:read", "claims:read:summary"],
            handler=_claims_read_handler,
        ),
        RegisteredTool(
            name="policy.read",
            description="Read synthetic insurance policy limits and coverage metadata.",
            required_scopes=["policy:read"],
            handler=_policy_read_handler,
        ),
        RegisteredTool(
            name="kyc.read_masked",
            description="Read masked synthetic customer KYC attributes.",
            required_scopes=["kyc:read:masked"],
            handler=_kyc_read_masked_handler,
        ),
        RegisteredTool(
            name="fraud.check",
            description="Evaluate duplicate invoices, repeated claims, and anomalous amounts.",
            required_scopes=["fraud:check", "claims:read:summary"],
            handler=_fraud_check_handler,
        ),
        RegisteredTool(
            name="alerts.create",
            description="Create a fraud alert flag on a synthetic claim.",
            required_scopes=["alerts:create"],
            handler=_alerts_create_handler,
        ),
        RegisteredTool(
            name="payment.request",
            description="Execute a simulated insurance claim payout within policy thresholds.",
            required_scopes=["payment:request"],
            handler=_payment_request_handler,
        ),
        RegisteredTool(
            name="memory.read",
            description="Read persistent agent memory within an isolated user/team namespace.",
            required_scopes=["memory:read", "claims:read", "kyc:read:masked", "claims:read:summary"],
            handler=_memory_read_handler,
        ),
        RegisteredTool(
            name="memory.write",
            description="Persist long-term memory within an isolated user/team namespace.",
            required_scopes=["memory:write", "decision:draft", "kyc:draft", "alerts:create"],
            handler=_memory_write_handler,
        ),
        RegisteredTool(
            name="memory.search",
            description="Search persistent agent memory within an isolated user/team namespace.",
            required_scopes=["memory:read", "claims:read", "kyc:read:masked", "claims:read:summary"],
            handler=_memory_search_handler,
        ),
        RegisteredTool(
            name="memory.update",
            description="Update non-expired memory within an isolated user/team namespace.",
            required_scopes=["memory:write", "decision:draft", "kyc:draft", "alerts:create"],
            handler=_memory_update_handler,
        ),
        RegisteredTool(
            name="memory.expire",
            description="Expire a long-term memory record within an isolated user/team namespace.",
            required_scopes=["memory:write", "decision:draft", "kyc:draft", "alerts:create"],
            handler=_memory_expire_handler,
        ),
        RegisteredTool(
            name="agent.invoke_fraud",
            description="Invoke isolated Fraud Check LangGraph subgraph with claim summary only.",
            required_scopes=["fraud:check"],
            handler=_invoke_fraud_subgraph_handler,
        ),
        RegisteredTool(
            name="agent.invoke_kyc",
            description="Invoke isolated KYC Validation LangGraph subgraph with masked identifiers.",
            required_scopes=["decision:draft", "claims:read"],
            handler=_invoke_kyc_subgraph_handler,
        ),
    ]
    for spec in specs:
        tool_registry.register(spec)


register_default_tools()
