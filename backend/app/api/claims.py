from __future__ import annotations

import asyncio
import json
from datetime import date
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, sessionmaker

from app.agents.claim_extractor import extract_text_from_pdf_bytes
from app.audit.recorder import verify_audit_chain
from app.checkpoint.operator_auth import OfficerAuthError, validate_human_approval_officer
from app.config.settings import get_settings
from app.database.session import get_db
from app.models.agent import Agent
from app.models.domain import Claim, Policy
from app.models.governance import SecurityEvent
from app.models.workflow import Approval, ApprovalHistory, PaymentTransaction, Task
from app.runner.claims_runner import (
    ApprovalAlreadyResolvedError,
    TaskNotFoundError,
    create_claims_task,
    execute_claims_task,
    resume_claims_approval,
)
from app.schemas.claims import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalDetailResponse,
    ApprovalHistoryRead,
    ApprovalRead,
    ClaimSubmitJson,
    ClaimSubmitResponse,
    TaskRead,
)
from app.schemas.synthetic import ClaimRead

router = APIRouter(tags=["claims-workflows"])

SAMPLE_PDF_DIR = Path(__file__).resolve().parents[3] / "data" / "sample_pdfs"


def get_checkpoint_db_path() -> str:
    return get_settings().checkpoint_db_path


def _session_factory_from_db(db: Session) -> sessionmaker[Session]:
    return sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind(), future=True)


def _enrich_approval_read(db: Session, approval: Approval) -> ApprovalRead:
    task = db.query(Task).filter(Task.id == approval.task_id).first()
    claim = (
        db.query(Claim).filter(Claim.id == task.claim_id).first()
        if (task is not None and task.claim_id is not None)
        else None
    )
    return ApprovalRead(
        id=approval.id,
        task_id=approval.task_id,
        thread_id=approval.thread_id,
        requested_by_agent_id=approval.requested_by_agent_id,
        action_type=approval.action_type,
        requested_amount=approval.requested_amount,
        reason=approval.reason,
        status=approval.status,
        officer_id=approval.officer_id,
        reviewer_id=approval.reviewer_id,
        reviewer_note=approval.reviewer_note,
        created_at=approval.created_at,
        decided_at=approval.decided_at,
        claim_id=task.claim_id if task else None,
        claim_number=claim.claim_number if claim else None,
        task_status=task.status if task else None,
        current_node=task.current_node if task else None,
    )


@router.post("/api/claims/submit", response_model=ClaimSubmitResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_claim(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    checkpoint_db_path: str = Depends(get_checkpoint_db_path),
) -> ClaimSubmitResponse:
    """Submit a synthetic claim or uploaded PDF claim into the Claims LangGraph workflow."""
    content_type = request.headers.get("content-type", "")
    claim_id: int | None = None
    policy_id: int | None = None
    officer_id = "claims.analyst"
    document_text = ""
    document_reference: str | None = None
    claimed_amount: float | None = None
    description: str | None = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        raw_claim_id = form.get("claim_id")
        raw_policy_id = form.get("policy_id")
        raw_amount = form.get("claimed_amount")
        officer_id = str(form.get("officer_id") or "claims.analyst")
        document_text = str(form.get("document_text") or "")
        description = str(form.get("description")) if form.get("description") else None

        if raw_claim_id not in (None, ""):
            claim_id = int(str(raw_claim_id))
        if raw_policy_id not in (None, ""):
            policy_id = int(str(raw_policy_id))
        if raw_amount not in (None, ""):
            claimed_amount = float(str(raw_amount))

        uploaded = form.get("file")
        if uploaded is not None and hasattr(uploaded, "read"):
            pdf_bytes = await uploaded.read()
            if pdf_bytes:
                SAMPLE_PDF_DIR.mkdir(parents=True, exist_ok=True)
                safe_name = f"upload-{uuid4().hex[:8]}.pdf"
                dest = SAMPLE_PDF_DIR / safe_name
                dest.write_bytes(pdf_bytes)
                document_reference = str(dest)
                try:
                    document_text = extract_text_from_pdf_bytes(pdf_bytes)
                except Exception:
                    document_text = pdf_bytes.decode("utf-8", errors="ignore")
    else:
        body = await request.json()
        parsed = ClaimSubmitJson.model_validate(body)
        claim_id = parsed.claim_id
        policy_id = parsed.policy_id
        officer_id = parsed.officer_id
        document_text = parsed.document_text
        claimed_amount = parsed.claimed_amount
        description = parsed.description

    if claim_id is None:
        target_policy = (
            db.query(Policy).filter(Policy.id == policy_id).first()
            if policy_id is not None
            else db.query(Policy).filter(Policy.status == "active").first()
        )
        if target_policy is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No valid policy available for uploaded claim.",
            )
        new_claim = Claim(
            claim_number=f"CLM-UPL-{uuid4().hex[:8].upper()}",
            customer_id=target_policy.customer_id,
            policy_id=target_policy.id,
            claim_type=target_policy.policy_type,
            incident_date=date.today(),
            claimed_amount=claimed_amount if claimed_amount is not None else 15000.0,
            description=description or "Uploaded synthetic PDF claim submission",
            invoice_number=f"INV-UPL-{uuid4().hex[:6].upper()}",
            provider_name="Uploaded Synthetic Provider",
            status="submitted",
        )
        db.add(new_claim)
        db.commit()
        db.refresh(new_claim)
        claim_id = new_claim.id
    else:
        existing_claim = db.query(Claim).filter(Claim.id == claim_id).first()
        if existing_claim is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Claim id={claim_id} not found.",
            )

    task = create_claims_task(
        db=db,
        claim_id=claim_id,
        officer_id=officer_id,
        document_reference=document_reference,
        document_text=document_text,
    )

    session_factory = _session_factory_from_db(db)
    background_tasks.add_task(
        execute_claims_task,
        task.id,
        session_factory=session_factory,
        checkpoint_db_path=checkpoint_db_path,
    )

    return ClaimSubmitResponse(
        task_id=task.id,
        task_code=task.task_code,
        thread_id=task.thread_id,
        claim_id=task.claim_id,
        status=task.status,
        message="Claim submitted to Claims LangGraph workflow.",
    )


@router.get("/api/claims", response_model=list[ClaimRead])
def list_all_claims(
    claim_status: str | None = Query(default=None, alias="status"),
    fraud_flag: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ClaimRead]:
    query = db.query(Claim)
    if claim_status:
        query = query.filter(Claim.status == claim_status)
    if fraud_flag is not None:
        query = query.filter(Claim.fraud_flag == fraud_flag)
    return query.order_by(Claim.id.desc()).offset(offset).limit(limit).all()


@router.get("/api/overview")
def get_control_tower_overview(db: Session = Depends(get_db)) -> dict:
    """Aggregate summary metrics for the Control Tower Overview dashboard."""
    from app.models.loan import LoanApplication

    chain = verify_audit_chain(db)
    return {
        "total_claims": db.query(Claim).count(),
        "claim_tasks": db.query(Task).filter(Task.workflow_type == "claims").count(),
        "total_loans": db.query(LoanApplication).count(),
        "approved_loans": db.query(LoanApplication).filter(LoanApplication.status == "approved").count(),
        "rejected_loans": db.query(LoanApplication)
        .filter(LoanApplication.status.in_(["rejected", "quarantined"]))
        .count(),
        "pending_loans": db.query(LoanApplication)
        .filter(
            LoanApplication.status.in_(
                [
                    "submitted",
                    "running",
                    "pending_agent_review",
                    "waiting_approval",
                    "escalated_to_manager",
                ]
            )
        )
        .count(),
        "running_tasks": db.query(Task).filter(Task.status == "running").count(),
        "waiting_tasks": db.query(Task).filter(Task.status == "waiting_approval").count(),
        "completed_tasks": db.query(Task).filter(Task.status == "completed").count(),
        "pending_approvals": db.query(Approval).filter(Approval.status == "pending").count(),
        "security_alerts": db.query(SecurityEvent).filter(SecurityEvent.blocked.is_(True)).count(),
        "active_agents": db.query(Agent).filter(Agent.status == "active").count(),
        "total_agents": db.query(Agent).count(),
        "audit_chain_valid": chain.valid,
    }


@router.get("/api/claims/{claim_id}")
def get_claim_detail(claim_id: int, db: Session = Depends(get_db)) -> dict:
    """Return claim details alongside its latest task, approval, and simulated payment."""
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if claim is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Claim id={claim_id} not found.",
        )
    latest_task = (
        db.query(Task)
        .filter(Task.claim_id == claim_id)
        .order_by(Task.id.desc())
        .first()
    )
    approvals = (
        db.query(Approval)
        .filter(Approval.task_id == latest_task.id)
        .order_by(Approval.id.desc())
        .all()
        if latest_task
        else []
    )
    payments = (
        db.query(PaymentTransaction)
        .filter(PaymentTransaction.claim_id == claim_id)
        .all()
    )
    return {
        "claim": ClaimRead.model_validate(claim).model_dump(),
        "latest_task": TaskRead.model_validate(latest_task).model_dump() if latest_task else None,
        "approvals": [_enrich_approval_read(db, a).model_dump() for a in approvals],
        "payments": [
            {
                "tx_reference": p.tx_reference,
                "amount": p.amount,
                "currency": p.currency,
                "status": p.status,
                "is_simulated": p.is_simulated,
            }
            for p in payments
        ],
    }


@router.get("/api/tasks/stream")
async def stream_tasks_sse(
    once: bool = Query(default=False, description="Send initial snapshot and close (for testing)"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Server-Sent Events (SSE) endpoint streaming live workflow task state updates."""
    session_factory = _session_factory_from_db(db)

    async def event_generator():
        last_signature = ""
        while True:
            with session_factory() as s:
                rows = s.query(Task).order_by(Task.updated_at.desc()).limit(30).all()
                payload_items = [
                    {
                        "id": t.id,
                        "task_code": t.task_code,
                        "thread_id": t.thread_id,
                        "workflow_type": t.workflow_type,
                        "agent_id": t.agent_id,
                        "claim_id": t.claim_id,
                        "status": t.status,
                        "current_node": t.current_node,
                        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
                    }
                    for t in rows
                ]
            serialized = json.dumps({"tasks": payload_items}, sort_keys=True)
            if serialized != last_signature:
                last_signature = serialized
                yield f"event: task_update\ndata: {serialized}\n\n"
            else:
                yield "event: heartbeat\ndata: {}\n\n"

            if once:
                break
            await asyncio.sleep(1.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.get("/api/tasks", response_model=list[TaskRead])
def list_tasks(
    task_status: str | None = Query(default=None, alias="status"),
    workflow_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[TaskRead]:
    query = db.query(Task)
    if task_status:
        query = query.filter(Task.status == task_status)
    if workflow_type:
        query = query.filter(Task.workflow_type == workflow_type)
    return query.order_by(Task.id.desc()).offset(offset).limit(limit).all()


@router.get("/api/tasks/{task_id}", response_model=TaskRead)
def get_task_detail(task_id: int, db: Session = Depends(get_db)) -> TaskRead:
    task = db.query(Task).filter(Task.id == task_id).first()
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task id={task_id} not found.",
        )
    return task


@router.get("/api/approvals", response_model=list[ApprovalRead])
def list_approvals(
    approval_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ApprovalRead]:
    query = db.query(Approval)
    if approval_status:
        query = query.filter(Approval.status == approval_status)
    rows = query.order_by(Approval.id.desc()).offset(offset).limit(limit).all()
    return [_enrich_approval_read(db, row) for row in rows]


@router.get("/api/approvals/{approval_id}", response_model=ApprovalDetailResponse)
def get_approval_detail(
    approval_id: int,
    db: Session = Depends(get_db),
) -> ApprovalDetailResponse:
    approval = db.query(Approval).filter(Approval.id == approval_id).first()
    if approval is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Approval id={approval_id} not found.",
        )
    task = db.query(Task).filter(Task.id == approval.task_id).first()
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task id={approval.task_id} not found.",
        )

    claim_dict = None
    if task.claim_id is not None:
        claim = db.query(Claim).filter(Claim.id == task.claim_id).first()
        if claim is not None:
            claim_dict = ClaimRead.model_validate(claim).model_dump()

    result_data = task.result or {}
    risk_results = {
        "shield_result": result_data.get("shield_result"),
        "policy_result": result_data.get("policy_result"),
        "kyc_result": result_data.get("kyc_result"),
        "fraud_result": result_data.get("fraud_result"),
        "extracted_claim_data": result_data.get("extracted_claim_data"),
        "decision_draft": result_data.get("decision_draft"),
    }

    history = (
        db.query(ApprovalHistory)
        .filter(ApprovalHistory.approval_id == approval.id)
        .order_by(ApprovalHistory.id.asc())
        .all()
    )

    return ApprovalDetailResponse(
        approval=_enrich_approval_read(db, approval),
        task=TaskRead.model_validate(task),
        claim=claim_dict,
        risk_results=risk_results,
        history=[ApprovalHistoryRead.model_validate(h) for h in history],
    )


def _handle_approval_decision(
    approval_id: int,
    decision: str,
    payload: ApprovalDecisionRequest | None,
    authorization: str | None,
    db: Session,
    checkpoint_db_path: str,
) -> ApprovalDecisionResponse:
    req = payload or ApprovalDecisionRequest()
    try:
        officer = validate_human_approval_officer(
            db=db,
            approval_id=approval_id,
            action=decision,
            authorization_header=authorization,
            reviewer_username=req.reviewer_username,
        )
    except OfficerAuthError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    try:
        approval, task = resume_claims_approval(
            approval_id=approval_id,
            decision=decision,
            reviewer_username=officer.username,
            note=req.note,
            officer=officer,
            session_factory=_session_factory_from_db(db),
            checkpoint_db_path=checkpoint_db_path,
        )
        return ApprovalDecisionResponse(
            approval=_enrich_approval_read(db, approval),
            task=TaskRead.model_validate(task),
            message=f"Decision '{decision}' recorded by {officer.username} and workflow resumed.",
        )
    except (LookupError, TaskNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalAlreadyResolvedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/api/approvals/{approval_id}/approve", response_model=ApprovalDecisionResponse)
def approve_task(
    approval_id: int,
    payload: ApprovalDecisionRequest | None = None,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    checkpoint_db_path: str = Depends(get_checkpoint_db_path),
) -> ApprovalDecisionResponse:
    return _handle_approval_decision(
        approval_id=approval_id,
        decision="approved",
        payload=payload,
        authorization=authorization,
        db=db,
        checkpoint_db_path=checkpoint_db_path,
    )


@router.post("/api/approvals/{approval_id}/reject", response_model=ApprovalDecisionResponse)
def reject_task(
    approval_id: int,
    payload: ApprovalDecisionRequest | None = None,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    checkpoint_db_path: str = Depends(get_checkpoint_db_path),
) -> ApprovalDecisionResponse:
    return _handle_approval_decision(
        approval_id=approval_id,
        decision="rejected",
        payload=payload,
        authorization=authorization,
        db=db,
        checkpoint_db_path=checkpoint_db_path,
    )


@router.post("/api/approvals/{approval_id}/cancel", response_model=ApprovalDecisionResponse)
def cancel_task(
    approval_id: int,
    payload: ApprovalDecisionRequest | None = None,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    checkpoint_db_path: str = Depends(get_checkpoint_db_path),
) -> ApprovalDecisionResponse:
    return _handle_approval_decision(
        approval_id=approval_id,
        decision="cancelled",
        payload=payload,
        authorization=authorization,
        db=db,
        checkpoint_db_path=checkpoint_db_path,
    )
