from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4
import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from jwt import InvalidTokenError
from pydantic import BaseModel, ConfigDict, Field, computed_field
from sqlalchemy import or_
from sqlalchemy.orm import Session, sessionmaker

from app.agents.claim_extractor import extract_text_from_pdf_bytes
from app.agents.loan_agents import (
    build_decision_entry,
    compute_rejection_attribution,
    enforce_single_approved_loan_and_reject_duplicates,
)
from app.agents.loan_ocr_verifier import (
    extract_and_prevalidate_documents,
    prevalidate_loan_submission,
)
from app.api.claims import get_checkpoint_db_path
from app.audit.recorder import audit_recorder
from app.checkpoint.masking import mask_pii_value
from app.checkpoint.operator_auth import OfficerAuthError, validate_portal_actor
from app.checkpoint.policy_engine import get_policy_engine
from app.config.settings import get_settings
from app.database.session import get_db
from app.models.governance import AuditLog
from app.models.loan import LoanApplication
from app.models.workflow import Task
from app.runner.loans_runner import create_loan_task, execute_loan_task
from app.schemas.subgraphs import (
    validate_aadhaar_verhoeff,
    validate_pan_regex,
)

router = APIRouter(prefix="/api/loans", tags=["loanguard-applications"])

LOAN_PDF_DIR = Path(__file__).resolve().parents[3] / "data" / "sample_pdfs"

DOC_FIELD_MAP = [
    ("pan_file", "PAN"),
    ("aadhaar_file", "Aadhaar"),
    ("salary_file", "Salary Slip"),
    ("bank_statement_file", "Bank Statement"),
    ("file", "Combined"),
]


class LoanApplyRequest(BaseModel):
    applicant_name: str = Field(..., min_length=2, max_length=160)
    applicant_email: str = Field(default="applicant@bank.synthetic.local", max_length=160)
    applicant_phone: str = Field(default="+91-9000011111", max_length=32)
    pan_number: str = Field(..., min_length=5, max_length=32)
    aadhaar_number: str = Field(..., min_length=6, max_length=32)
    employment_type: str = Field(default="salaried")
    monthly_income: float = Field(..., ge=0.0)
    existing_emi: float = Field(default=0.0, ge=0.0)
    bank_branch: str = Field(default="HDFC Retail Lending Desk", max_length=160)
    loan_type: str = Field(default="personal_loan")
    requested_amount: float = Field(..., gt=0.0)
    tenure_months: int = Field(default=24, ge=3, le=360)
    purpose: str = Field(default="Personal banking loan request")
    submitted_documents: list[str] = Field(
        default_factory=lambda: ["PAN", "Aadhaar", "Salary Slip", "Bank Statement"]
    )
    document_text: str = ""
    officer_id: str = "claims.analyst"
    workflow_mode: str = "legacy_auto"
    applicant_username: str | None = None


class LoanApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_number: str
    customer_id: int | None
    applicant_name: str
    applicant_email: str
    applicant_phone: str
    masked_pan: str
    masked_aadhaar: str
    employment_type: str
    monthly_income: float
    existing_emi: float
    bank_branch: str
    loan_type: str
    requested_amount: float
    tenure_months: int
    purpose: str
    submitted_documents: list[str]
    document_files: list[dict[str, Any]] | None = None
    workflow_mode: str = "legacy_auto"
    applicant_username: str | None = None
    proposed_emi: float
    dti_ratio: float
    status: str
    document_verification_result: dict[str, Any] | None = None
    kyc_result: dict[str, Any] | None = None
    financial_result: dict[str, Any] | None = None
    eligibility_result: dict[str, Any] | None = None
    fraud_result: dict[str, Any] | None = None
    decision_result: dict[str, Any] | None = None
    verification_report: dict[str, Any] | None = None
    agent_decision: str | None = None
    agent_reviewer: str | None = None
    agent_notes: str | None = None
    agent_decided_at: datetime | None = None
    manager_decision: str | None = None
    manager_reviewer: str | None = None
    manager_notes: str | None = None
    manager_decided_at: datetime | None = None
    task_id: int | None = None
    thread_id: str | None = None
    created_by: str
    created_at: datetime
    updated_at: datetime | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def decision_history(self) -> list[dict[str, Any]]:
        dr = self.decision_result or {}
        return list(dr.get("decision_history") or [])

    @computed_field  # type: ignore[prop-decorator]
    @property
    def rejection_attribution(self) -> dict[str, Any] | None:
        dr = self.decision_result or {}
        if dr.get("rejection_attribution"):
            return dict(dr["rejection_attribution"])
        return compute_rejection_attribution(
            decision_history=list(dr.get("decision_history") or []),
            application_status=self.status,
            agent_decision=self.agent_decision,
            agent_reviewer=self.agent_reviewer,
            agent_notes=self.agent_notes,
            manager_decision=self.manager_decision,
            manager_reviewer=self.manager_reviewer,
            manager_notes=self.manager_notes,
            verification_report=self.verification_report,
        )


class AgentDecisionRequest(BaseModel):
    decision: Literal["approved", "reject_and_escalate"]
    note: str = Field(default="", max_length=2000)


class ManagerDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=2000)


def _session_factory_from_db(db: Session) -> sessionmaker[Session]:
    return sessionmaker(autocommit=False, autoflush=False, bind=db.get_bind(), future=True)


def _optional_username_from_auth(authorization: str | None) -> str | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    try:
        decoded = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return str(decoded.get("username") or "").strip() or None
    except InvalidTokenError:
        return None


@router.post("/extract-and-validate")
async def extract_and_validate_loan_documents(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Extract applicant details from uploaded Aadhaar, PAN, Salary Slip, and Bank Statement
    via OCR + AI, auto-populate form fields, and return pre-submission validation results.
    """
    form = await request.form()
    uploaded_blobs: list[dict[str, Any]] = []
    for field_name, doc_label in DOC_FIELD_MAP:
        uploaded = form.get(field_name)
        if uploaded is not None and hasattr(uploaded, "read"):
            raw_bytes = await uploaded.read()
            if raw_bytes:
                uploaded_blobs.append(
                    {
                        "doc_type": doc_label,
                        "filename": str(getattr(uploaded, "filename", "") or f"{field_name}.pdf"),
                        "mime_type": str(getattr(uploaded, "content_type", "") or "application/octet-stream"),
                        "bytes": raw_bytes,
                    }
                )

    docs_raw = str(form.get("submitted_documents") or "")
    submitted_docs = [d.strip() for d in docs_raw.split(",") if d.strip()]
    entered_fields = {
        "applicant_name": form.get("applicant_name") or "",
        "pan_number": form.get("pan_number") or "",
        "aadhaar_number": form.get("aadhaar_number") or "",
        "monthly_income": form.get("monthly_income") or "",
        "existing_emi": form.get("existing_emi") or "",
        "requested_amount": form.get("requested_amount") or "",
        "tenure_months": form.get("tenure_months") or "",
        "bank_branch": form.get("bank_branch") or "",
        "document_text": form.get("document_text") or "",
        "submitted_documents": submitted_docs,
    }
    rules = get_policy_engine().raw_policy.get("loan_eligibility_rules", {})
    result = extract_and_prevalidate_documents(
        uploaded_blobs=uploaded_blobs,
        entered_fields=entered_fields,
        rules=rules,
    )
    ext = result.get("extracted_fields") or {}
    pan_candidate = str(entered_fields.get("pan_number") or ext.get("pan_number") or "").strip()
    aadhaar_candidate = str(entered_fields.get("aadhaar_number") or ext.get("aadhaar_number") or "").strip()
    filters = []
    if pan_candidate:
        filters.append(LoanApplication.masked_pan == str(mask_pii_value("synthetic_pan", pan_candidate)))
    if aadhaar_candidate:
        filters.append(LoanApplication.masked_aadhaar == str(mask_pii_value("synthetic_aadhaar", aadhaar_candidate)))
    if filters:
        existing_approved = (
            db.query(LoanApplication)
            .filter(LoanApplication.status == "approved", or_(*filters))
            .first()
        )
        if existing_approved is not None:
            msg = (
                f"Applicant already has an approved loan ({existing_approved.application_number}). "
                "Duplicate loan submission is blocked."
            )
            result["validation"]["invalid_documents"].append(msg)
            result["validation"]["valid_for_submission"] = False
    return result


@router.post("/apply", status_code=status.HTTP_202_ACCEPTED)
async def submit_loan_application(
    request: Request,
    background_tasks: BackgroundTasks,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    checkpoint_db_path: str = Depends(get_checkpoint_db_path),
) -> dict[str, Any]:
    """Submit a bank loan application (JSON or multipart files) to LoanGuard AI + OCR workflow."""
    content_type = request.headers.get("content-type", "")
    document_reference: str | None = None
    document_text = ""
    document_files: list[dict[str, Any]] = []
    auth_username = _optional_username_from_auth(authorization)

    if "multipart/form-data" in content_type:
        form = await request.form()
        docs_raw = str(form.get("submitted_documents") or "")
        docs_list = [d.strip() for d in docs_raw.split(",") if d.strip()]
        req = LoanApplyRequest(
            applicant_name=str(form.get("applicant_name") or "Synthetic Loan Applicant"),
            applicant_email=str(form.get("applicant_email") or "applicant@bank.synthetic.local"),
            applicant_phone=str(form.get("applicant_phone") or "+91-9000011111"),
            pan_number=str(form.get("pan_number") or "TEST-PAN-ABCDE1234F"),
            aadhaar_number=str(form.get("aadhaar_number") or "TEST-AADHAAR-543219876542"),
            employment_type=str(form.get("employment_type") or "salaried"),
            monthly_income=float(form.get("monthly_income") or 65000),
            existing_emi=float(form.get("existing_emi") or 5000),
            bank_branch=str(form.get("bank_branch") or "HDFC Retail Lending Desk"),
            loan_type=str(form.get("loan_type") or "personal_loan"),
            requested_amount=float(form.get("requested_amount") or 75000),
            tenure_months=int(form.get("tenure_months") or 24),
            purpose=str(form.get("purpose") or "Online loan application"),
            submitted_documents=docs_list,
            document_text=str(form.get("document_text") or ""),
            officer_id=str(form.get("officer_id") or auth_username or "claims.analyst"),
            workflow_mode=str(form.get("workflow_mode") or "legacy_auto"),
            applicant_username=str(form.get("applicant_username") or auth_username or "") or None,
        )
        document_text = req.document_text

        LOAN_PDF_DIR.mkdir(parents=True, exist_ok=True)
        for field_name, doc_label in DOC_FIELD_MAP:
            uploaded = form.get(field_name)
            if uploaded is not None and hasattr(uploaded, "read"):
                raw_bytes = await uploaded.read()
                if not raw_bytes:
                    continue
                orig_name = str(getattr(uploaded, "filename", "") or f"{field_name}.pdf")
                suffix = Path(orig_name).suffix.lower() or ".pdf"
                mime_type = str(getattr(uploaded, "content_type", "") or "application/pdf")
                dest = LOAN_PDF_DIR / f"loan-{field_name}-{uuid4().hex[:8]}{suffix}"
                dest.write_bytes(raw_bytes)
                if field_name == "file" and document_reference is None:
                    document_reference = str(dest)
                    try:
                        document_text = document_text or extract_text_from_pdf_bytes(raw_bytes)
                    except Exception:
                        document_text = document_text or raw_bytes.decode("utf-8", errors="ignore")
                document_files.append(
                    {
                        "doc_type": doc_label,
                        "filename": orig_name,
                        "mime_type": mime_type,
                        "size_bytes": len(raw_bytes),
                        "stored_path": str(dest),
                    }
                )
                if doc_label != "Combined" and doc_label not in req.submitted_documents:
                    req.submitted_documents.append(doc_label)
    else:
        body = await request.json()
        req = LoanApplyRequest.model_validate(body)
        document_text = req.document_text
        if not req.applicant_username and auth_username:
            req.applicant_username = auth_username

    # Gatekeeper check: Aadhaar must be 12 digits and name/IDs must match across all documents
    precheck = prevalidate_loan_submission(
        applicant_name=req.applicant_name.strip(),
        pan_number=req.pan_number.strip(),
        aadhaar_number=req.aadhaar_number.strip(),
        document_files=document_files,
        document_text=document_text,
    )
    if not precheck["valid"]:
        for fmeta in document_files:
            try:
                Path(str(fmeta.get("stored_path") or "")).unlink(missing_ok=True)
            except Exception:
                pass
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot apply for loan: " + " | ".join(precheck["errors"]),
        )

    # Validate raw PAN & Aadhaar syntax ephemerally, persist ONLY masked identifiers
    pan_valid, _ = validate_pan_regex(req.pan_number)
    aadhaar_valid, _ = validate_aadhaar_verhoeff(req.aadhaar_number)
    masked_pan_val = str(mask_pii_value("synthetic_pan", req.pan_number))
    masked_aadhaar_val = str(mask_pii_value("synthetic_aadhaar", req.aadhaar_number))

    existing_approved = (
        db.query(LoanApplication)
        .filter(
            LoanApplication.status == "approved",
            or_(
                LoanApplication.masked_pan == masked_pan_val,
                LoanApplication.masked_aadhaar == masked_aadhaar_val,
            ),
        )
        .first()
    )
    if existing_approved is not None:
        for fmeta in document_files:
            try:
                Path(str(fmeta.get("stored_path") or "")).unlink(missing_ok=True)
            except Exception:
                pass
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot apply for loan: Applicant already has an approved loan "
                f"({existing_approved.application_number}). Duplicate loan submission is not permitted."
            ),
        )

    app_number = f"LN-2026-{uuid4().hex[:6].upper()}"
    loan_app = LoanApplication(
        application_number=app_number,
        applicant_name=req.applicant_name.strip(),
        applicant_email=req.applicant_email.strip(),
        applicant_phone=req.applicant_phone.strip(),
        masked_pan=masked_pan_val,
        masked_aadhaar=masked_aadhaar_val,
        employment_type=req.employment_type,
        monthly_income=req.monthly_income,
        existing_emi=req.existing_emi,
        bank_branch=req.bank_branch.strip(),
        loan_type=req.loan_type,
        requested_amount=req.requested_amount,
        tenure_months=req.tenure_months,
        purpose=req.purpose,
        submitted_documents=req.submitted_documents,
        document_reference=document_reference,
        document_files=document_files,
        workflow_mode=req.workflow_mode,
        applicant_username=req.applicant_username or auth_username,
        status="submitted",
        created_by=req.applicant_username or auth_username or req.officer_id,
    )
    db.add(loan_app)
    db.commit()
    db.refresh(loan_app)

    task = create_loan_task(
        db=db,
        application=loan_app,
        officer_id=req.officer_id,
        document_text=document_text,
        submitted_pan_valid=pan_valid,
        submitted_aadhaar_valid=aadhaar_valid,
    )

    factory = _session_factory_from_db(db)
    background_tasks.add_task(
        execute_loan_task,
        task.id,
        session_factory=factory,
        checkpoint_db_path=checkpoint_db_path,
    )

    return {
        "application_id": loan_app.id,
        "application_number": loan_app.application_number,
        "task_id": task.id,
        "task_code": task.task_code,
        "thread_id": task.thread_id,
        "status": task.status,
        "workflow_mode": loan_app.workflow_mode,
        "message": "Loan application submitted to LoanGuard AI + OCR verification pipeline.",
    }


@router.get("/stream")
async def stream_loan_applications(
    once: bool = Query(default=False),
    applicant_username: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Real-time SSE stream of loan application status and verification updates."""
    session_factory = _session_factory_from_db(db)

    async def event_generator():
        last_sig = ""
        while True:
            with session_factory() as s:
                query = s.query(LoanApplication)
                if applicant_username:
                    query = query.filter(LoanApplication.applicant_username == applicant_username)
                rows = query.order_by(LoanApplication.updated_at.desc()).limit(50).all()
                items = [
                    {
                        "id": r.id,
                        "application_number": r.application_number,
                        "applicant_name": r.applicant_name,
                        "status": r.status,
                        "workflow_mode": r.workflow_mode,
                        "agent_decision": r.agent_decision,
                        "manager_decision": r.manager_decision,
                        "all_requirements_met": bool(
                            (r.verification_report or {}).get("all_requirements_met", False)
                        ),
                        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                    }
                    for r in rows
                ]
            serialized = json.dumps({"applications": items}, sort_keys=True)
            if serialized != last_sig:
                last_sig = serialized
                yield f"event: loan_update\ndata: {serialized}\n\n"
            else:
                yield "event: heartbeat\ndata: {}\n\n"
            if once:
                break
            await asyncio.sleep(1.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.get("", response_model=list[LoanApplicationRead])
def list_loan_applications(
    loan_status: str | None = Query(default=None, alias="status"),
    workflow_mode: str | None = Query(default=None),
    applicant_username: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[LoanApplicationRead]:
    query = db.query(LoanApplication)
    if loan_status:
        query = query.filter(LoanApplication.status == loan_status)
    if workflow_mode:
        query = query.filter(LoanApplication.workflow_mode == workflow_mode)
    if applicant_username:
        query = query.filter(LoanApplication.applicant_username == applicant_username)
    return query.order_by(LoanApplication.id.desc()).limit(limit).all()


@router.get("/{application_id}", response_model=LoanApplicationRead)
def get_loan_application(application_id: int, db: Session = Depends(get_db)) -> LoanApplicationRead:
    row = db.query(LoanApplication).filter(LoanApplication.id == application_id).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"LoanApplication id={application_id} not found.",
        )
    return row


@router.get("/{application_id}/report")
def get_loan_verification_report(
    application_id: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return full AI + OCR verification report and audit trail for an application."""
    row = db.query(LoanApplication).filter(LoanApplication.id == application_id).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"LoanApplication id={application_id} not found.",
        )
    audit_events = (
        db.query(AuditLog)
        .filter(
            AuditLog.resource_type == "loan_application",
            AuditLog.resource_id == str(application_id),
        )
        .order_by(AuditLog.sequence_no.asc())
        .all()
    )
    return {
        "application": LoanApplicationRead.model_validate(row).model_dump(),
        "verification_report": row.verification_report,
        "audit_trail": [
            {
                "event_id": evt.event_id,
                "sequence_no": evt.sequence_no,
                "actor_id": evt.actor_id,
                "action": evt.action,
                "decision": evt.decision,
                "reason": evt.reason,
                "created_at": evt.created_at.isoformat() if evt.created_at else None,
            }
            for evt in audit_events
        ],
    }


@router.post("/{application_id}/agent-decision", response_model=LoanApplicationRead)
def submit_agent_decision(
    application_id: int,
    payload: AgentDecisionRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LoanApplicationRead:
    """
    Loan Agent level review:
    - 'approved': allowed only when all AI/OCR document & policy requirements match.
    - 'reject_and_escalate': rejects at agent level and forwards to Bank Manager for audit.
    """
    try:
        actor = validate_portal_actor(
            db=db,
            resource_id=str(application_id),
            action="loan.agent_decision",
            allowed_roles={"loan_agent", "admin"},
            authorization_header=authorization,
        )
    except OfficerAuthError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    row = db.query(LoanApplication).filter(LoanApplication.id == application_id).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"LoanApplication id={application_id} not found.",
        )
    if row.status != "pending_agent_review":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Application is in status '{row.status}', expected 'pending_agent_review'.",
        )

    report = dict(row.verification_report or {})
    all_met = bool(report.get("all_requirements_met", False))
    now = datetime.now(timezone.utc)

    if payload.decision == "approved":
        if not all_met:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Cannot approve at agent level because document mismatches, missing information, "
                    "or policy violations were detected. Reject and forward to the Bank Manager."
                ),
            )
        try:
            enforce_single_approved_loan_and_reject_duplicates(
                db, row, reviewer=actor.username
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=str(exc)
            ) from exc
        tx_ref = f"SIM-LOAN-{row.application_number}"
        row.status = "approved"
        row.agent_decision = "approved"
        row.agent_reviewer = actor.username
        row.agent_notes = payload.note.strip() or "All documents and bank policy criteria verified and approved by Loan Agent."
        row.agent_decided_at = now
        row.updated_at = now
        existing_history = list((row.decision_result or {}).get("decision_history") or [])
        existing_history.append(
            build_decision_entry(
                step=len(existing_history) + 1,
                agent_name=f"{actor.username} (Loan Agent)",
                agent_id=f"USR-{actor.username}",
                role="Human Loan Agent Reviewer",
                stage="agent_review",
                outcome="APPROVED",
                reason=row.agent_notes,
                failed_conditions=[],
                remarks=row.agent_notes,
            )
        )
        row.decision_result = {
            **(row.decision_result or {}),
            "sanctioned": True,
            "sanction_reference": tx_ref,
            "sanctioned_amount": row.requested_amount,
            "is_simulated": True,
            "final_status": "approved",
            "approved_by": actor.username,
            "decision_history": existing_history,
            "rejection_attribution": None,
        }
        if row.task_id:
            task = db.query(Task).filter(Task.id == row.task_id).first()
            if task is not None:
                task.status = "completed"
                task.current_node = "agent_approved"
                task.updated_at = now
        audit_recorder.record(
            db=db,
            actor_type="human_operator",
            actor_id=actor.username,
            action="loan.agent_approved",
            resource_type="loan_application",
            resource_id=str(row.id),
            decision="ALLOW",
            task_id=row.task_id,
            thread_id=row.thread_id,
            event_type="approval_decision",
            reason=row.agent_notes,
            details={"sanction_reference": tx_ref, "role": actor.role},
        )
    else:
        issues = (
            list(report.get("mismatches") or [])
            + list(report.get("missing_information") or [])
            + list(report.get("policy_violations") or [])
        )
        default_note = (
            "Rejected at agent level and forwarded to Bank Manager: " + "; ".join(issues)
            if issues
            else "Rejected at agent level and forwarded to Bank Manager for further auditing."
        )
        row.status = "escalated_to_manager"
        row.agent_decision = "rejected_forwarded"
        row.agent_reviewer = actor.username
        row.agent_notes = payload.note.strip() or default_note
        row.agent_decided_at = now
        row.updated_at = now
        existing_history = list((row.decision_result or {}).get("decision_history") or [])
        existing_history.append(
            build_decision_entry(
                step=len(existing_history) + 1,
                agent_name=f"{actor.username} (Loan Agent)",
                agent_id=f"USR-{actor.username}",
                role="Human Loan Agent Reviewer",
                stage="agent_review",
                outcome="ESCALATED_TO_MANAGER",
                reason=row.agent_notes,
                failed_conditions=issues,
                remarks=row.agent_notes,
            )
        )
        attribution = compute_rejection_attribution(
            decision_history=existing_history,
            application_status="escalated_to_manager",
            agent_decision="rejected_forwarded",
            agent_reviewer=actor.username,
            agent_notes=row.agent_notes,
            verification_report=report,
        )
        row.decision_result = {
            **(row.decision_result or {}),
            "sanctioned": False,
            "escalated_to_manager": True,
            "escalated_by": actor.username,
            "final_status": "escalated_to_manager",
            "decision_history": existing_history,
            "rejection_attribution": attribution,
        }
        if row.task_id:
            task = db.query(Task).filter(Task.id == row.task_id).first()
            if task is not None:
                task.status = "waiting_approval"
                task.current_node = "escalated_to_manager"
                task.updated_at = now
        audit_recorder.record(
            db=db,
            actor_type="human_operator",
            actor_id=actor.username,
            action="loan.agent_rejected_escalated",
            resource_type="loan_application",
            resource_id=str(row.id),
            decision="NEEDS_APPROVAL",
            task_id=row.task_id,
            thread_id=row.thread_id,
            event_type="approval_decision",
            reason=row.agent_notes,
            details={"issues": issues, "role": actor.role},
        )

    db.commit()
    db.refresh(row)
    return row


@router.post("/{application_id}/manager-decision", response_model=LoanApplicationRead)
def submit_manager_decision(
    application_id: int,
    payload: ManagerDecisionRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LoanApplicationRead:
    """
    Bank Manager final audit decision on applications escalated by a Loan Agent.
    """
    try:
        actor = validate_portal_actor(
            db=db,
            resource_id=str(application_id),
            action="loan.manager_decision",
            allowed_roles={"bank_manager", "admin"},
            authorization_header=authorization,
        )
    except OfficerAuthError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    row = db.query(LoanApplication).filter(LoanApplication.id == application_id).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"LoanApplication id={application_id} not found.",
        )
    if row.status != "escalated_to_manager":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Application is in status '{row.status}', expected 'escalated_to_manager'.",
        )

    now = datetime.now(timezone.utc)
    row.manager_decision = payload.decision
    row.manager_reviewer = actor.username
    row.manager_decided_at = now
    row.updated_at = now

    if payload.decision == "approved":
        try:
            enforce_single_approved_loan_and_reject_duplicates(
                db, row, reviewer=actor.username
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=str(exc)
            ) from exc
        tx_ref = f"SIM-LOAN-{row.application_number}"
        row.status = "approved"
        row.manager_notes = payload.note.strip() or "Bank Manager audit completed: final approval & sanction granted."
        existing_history = list((row.decision_result or {}).get("decision_history") or [])
        existing_history.append(
            build_decision_entry(
                step=len(existing_history) + 1,
                agent_name=f"{actor.username} (Bank Manager)",
                agent_id=f"USR-{actor.username}",
                role="Bank Manager Final Auditor",
                stage="manager_audit",
                outcome="APPROVED",
                reason=row.manager_notes,
                failed_conditions=[],
                remarks=row.manager_notes,
            )
        )
        row.decision_result = {
            **(row.decision_result or {}),
            "sanctioned": True,
            "sanction_reference": tx_ref,
            "sanctioned_amount": row.requested_amount,
            "is_simulated": True,
            "final_status": "approved",
            "manager_override": True,
            "approved_by": actor.username,
            "decision_history": existing_history,
            "rejection_attribution": None,
        }
        if row.task_id:
            task = db.query(Task).filter(Task.id == row.task_id).first()
            if task is not None:
                task.status = "completed"
                task.current_node = "manager_approved"
                task.updated_at = now
        audit_recorder.record(
            db=db,
            actor_type="human_operator",
            actor_id=actor.username,
            action="loan.manager_final_approved",
            resource_type="loan_application",
            resource_id=str(row.id),
            decision="ALLOW",
            task_id=row.task_id,
            thread_id=row.thread_id,
            event_type="approval_decision",
            reason=row.manager_notes,
            details={"sanction_reference": tx_ref, "role": actor.role},
        )
    else:
        row.status = "rejected"
        row.manager_notes = payload.note.strip() or "Bank Manager audit completed: final rejection upheld."
        existing_history = list((row.decision_result or {}).get("decision_history") or [])
        report = dict(row.verification_report or {})
        issues = (
            list(report.get("mismatches") or [])
            + list(report.get("missing_information") or [])
            + list(report.get("policy_violations") or [])
        )
        existing_history.append(
            build_decision_entry(
                step=len(existing_history) + 1,
                agent_name=f"{actor.username} (Bank Manager)",
                agent_id=f"USR-{actor.username}",
                role="Bank Manager Final Auditor",
                stage="manager_audit",
                outcome="REJECTED",
                reason=row.manager_notes,
                failed_conditions=issues,
                remarks=row.manager_notes,
            )
        )
        attribution = compute_rejection_attribution(
            decision_history=existing_history,
            application_status="rejected",
            agent_decision=row.agent_decision,
            agent_reviewer=row.agent_reviewer,
            agent_notes=row.agent_notes,
            manager_decision="rejected",
            manager_reviewer=actor.username,
            manager_notes=row.manager_notes,
            verification_report=report,
        )
        row.decision_result = {
            **(row.decision_result or {}),
            "sanctioned": False,
            "final_status": "rejected",
            "rejected_by": actor.username,
            "decision_history": existing_history,
            "rejection_attribution": attribution,
        }
        if row.task_id:
            task = db.query(Task).filter(Task.id == row.task_id).first()
            if task is not None:
                task.status = "completed"
                task.current_node = "manager_rejected"
                task.updated_at = now
        audit_recorder.record(
            db=db,
            actor_type="human_operator",
            actor_id=actor.username,
            action="loan.manager_final_rejected",
            resource_type="loan_application",
            resource_id=str(row.id),
            decision="DENY",
            task_id=row.task_id,
            thread_id=row.thread_id,
            event_type="approval_decision",
            reason=row.manager_notes,
            details={"role": actor.role},
        )

    db.commit()
    db.refresh(row)
    return row
