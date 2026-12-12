from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, sessionmaker

from app.api.claims import get_checkpoint_db_path
from app.checkpoint.badges import issue_badge
from app.checkpoint.masking import apply_column_masking
from app.checkpoint.service import checkpoint_service
from app.database.session import get_db
from app.models.agent import Agent
from app.models.domain import Claim, Customer
from app.models.governance import AuditLog
from app.models.workflow import Task
from app.schemas.claims import TaskRead
from app.schemas.subgraphs import (
    FraudCheckRequest,
    FraudSubgraphOutput,
    KYCSubgraphOutput,
    KYCValidationRequest,
)

router = APIRouter(tags=["kyc-fraud-workflows"])


@router.get("/api/customers")
def list_masked_customers(
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return customers with PII columns masked for safe UI selection."""
    customers = db.query(Customer).order_by(Customer.id.asc()).offset(offset).limit(limit).all()
    masked_cols = ["synthetic_aadhaar", "synthetic_pan", "email", "phone", "address", "dob"]
    return [
        apply_column_masking(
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
            },
            masked_cols,
        )
        for c in customers
    ]


@router.post("/api/kyc/validate")
def run_kyc_workflow(
    payload: KYCValidationRequest,
    db: Session = Depends(get_db),
    checkpoint_db_path: str = Depends(get_checkpoint_db_path),
) -> dict:
    """Execute the standalone 10-node KYC LangGraph workflow via Checkpoint."""
    customer = db.query(Customer).filter(Customer.id == payload.customer_id).first()
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer id={payload.customer_id} not found.",
        )

    claims_agent = db.query(Agent).filter(Agent.name == "Claims Agent").first()
    kyc_agent = db.query(Agent).filter(Agent.name == "KYC Agent").first()
    if kyc_agent is None or kyc_agent.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="KYC Agent is disabled and cannot execute.",
        )

    task_code = f"KYC-{uuid4().hex[:10].upper()}"
    thread_id = f"kyc-thread-{task_code.lower()}"
    task = Task(
        task_code=task_code,
        thread_id=thread_id,
        workflow_type="kyc",
        agent_id=kyc_agent.id,
        customer_id=customer.id,
        status="running",
        current_node="receive_kyc_documents",
        payload=payload.model_dump(exclude={"submitted_aadhaar", "submitted_pan"}),
        created_by="kyc.officer",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    invoker = claims_agent if (claims_agent and claims_agent.status == "active") else kyc_agent
    badge = issue_badge(db, invoker.id, expires_in_seconds=900)
    res = checkpoint_service.authorize_and_execute(
        db=db,
        token=badge.token,
        tool_name="agent.invoke_kyc",
        params={
            "customer_id": payload.customer_id,
            "submitted_name": payload.submitted_name,
            "submitted_dob": payload.submitted_dob,
            "submitted_aadhaar": payload.submitted_aadhaar,
            "submitted_pan": payload.submitted_pan,
            "document_text": payload.document_text,
            "parent_thread_id": thread_id,
            "_checkpoint_db_path": checkpoint_db_path,
        },
    )

    if not res.allowed or not res.data:
        task.status = "failed"
        task.result = {"errors": [res.reason]}
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=res.reason)

    validated = KYCSubgraphOutput.model_validate(res.data)
    task.status = "waiting_approval" if validated.requires_human_review else "completed"
    task.current_node = "prepare_kyc_summary"
    task.result = {
        "kyc_result": validated.model_dump(),
        "sub_thread_id": res.data.get("sub_thread_id"),
        "inter_agent_audit_id": res.data.get("inter_agent_audit_id"),
    }
    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)

    return {
        "task": TaskRead.model_validate(task).model_dump(),
        "kyc_result": validated.model_dump(),
    }


@router.post("/api/fraud/check")
def run_fraud_workflow(
    payload: FraudCheckRequest,
    db: Session = Depends(get_db),
    checkpoint_db_path: str = Depends(get_checkpoint_db_path),
) -> dict:
    """Execute the standalone 7-node Fraud Check LangGraph workflow via Checkpoint."""
    claim = db.query(Claim).filter(Claim.id == payload.claim_id).first()
    if claim is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Claim id={payload.claim_id} not found.",
        )

    claims_agent = db.query(Agent).filter(Agent.name == "Claims Agent").first()
    fraud_agent = db.query(Agent).filter(Agent.name == "Fraud Check Agent").first()
    if claims_agent is None or claims_agent.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Claims Agent is disabled.")
    if fraud_agent is None or fraud_agent.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Fraud Check Agent is disabled.")

    task_code = f"FRD-{uuid4().hex[:10].upper()}"
    thread_id = f"frd-thread-{task_code.lower()}"
    summary_only = {
        "claim_id": claim.id,
        "claim_number": claim.claim_number,
        "policy_id": claim.policy_id,
        "claim_type": claim.claim_type,
        "claimed_amount": claim.claimed_amount,
        "invoice_number": claim.invoice_number,
        "provider_name": claim.provider_name,
        "incident_date": claim.incident_date.isoformat(),
    }

    task = Task(
        task_code=task_code,
        thread_id=thread_id,
        workflow_type="fraud",
        agent_id=fraud_agent.id,
        claim_id=claim.id,
        status="running",
        current_node="receive_claim_summary",
        payload=summary_only,
        created_by="fraud.reviewer",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    badge = issue_badge(db, claims_agent.id, expires_in_seconds=900)
    res = checkpoint_service.authorize_and_execute(
        db=db,
        token=badge.token,
        tool_name="agent.invoke_fraud",
        params={
            "claim_id": claim.id,
            "claim_summary": summary_only,
            "parent_thread_id": thread_id,
            "_checkpoint_db_path": checkpoint_db_path,
        },
    )

    if not res.allowed or not res.data:
        task.status = "failed"
        task.result = {"errors": [res.reason]}
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=res.reason)

    validated = FraudSubgraphOutput.model_validate(res.data)
    task.status = "completed"
    task.current_node = "generate_fraud_summary"
    task.result = {
        "fraud_result": validated.model_dump(),
        "sub_thread_id": res.data.get("sub_thread_id"),
        "inter_agent_audit_id": res.data.get("inter_agent_audit_id"),
    }
    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)

    return {
        "task": TaskRead.model_validate(task).model_dump(),
        "fraud_result": validated.model_dump(),
    }


@router.get("/api/workflows/executions")
def list_agent_executions(
    limit: int = Query(default=30, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return inter-agent and subgraph execution audit trail without exposing raw PII."""
    logs = (
        db.query(AuditLog)
        .filter(
            AuditLog.actor_type.in_(["inter_agent", "agent", "workflow"])
        )
        .order_by(AuditLog.sequence_no.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": log.id,
            "sequence_no": log.sequence_no,
            "actor_type": log.actor_type,
            "actor_id": log.actor_id,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "decision": log.decision,
            "details": log.details,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]
