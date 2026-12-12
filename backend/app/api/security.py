from __future__ import annotations

from datetime import datetime
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.governance import SecurityEvent
from app.security.hmac_signer import HmacVerificationError, verify_checkpoint_response
from app.security.shield import security_shield

router = APIRouter(prefix="/api/security", tags=["security-shield"])


class SecurityEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    alert_type: str
    severity: str
    task_id: int | None
    claim_id: int | None
    source_name: str
    document_status: str
    quarantine_status: str
    detection_reasons: list[str]
    masked_summary: str | None
    blocked: bool
    created_at: datetime


class HmacVerifyRequest(BaseModel):
    tool_name: str
    decision: str
    data: dict[str, Any] | None = None
    signature: dict[str, Any]


@router.get("/events", response_model=list[SecurityEventRead])
def list_security_events(
    event_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[SecurityEventRead]:
    query = db.query(SecurityEvent)
    if event_type:
        query = query.filter(SecurityEvent.event_type == event_type)
    if severity:
        query = query.filter(SecurityEvent.severity == severity)
    return query.order_by(SecurityEvent.id.desc()).limit(limit).all()


@router.get("/quarantined", response_model=list[SecurityEventRead])
def list_quarantined_documents(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[SecurityEventRead]:
    return (
        db.query(SecurityEvent)
        .filter(SecurityEvent.quarantine_status == "quarantined")
        .order_by(SecurityEvent.id.desc())
        .limit(limit)
        .all()
    )


@router.get("/pii-events", response_model=list[SecurityEventRead])
def list_pii_masking_events(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[SecurityEventRead]:
    return (
        db.query(SecurityEvent)
        .filter(SecurityEvent.event_type == "pii_masking")
        .order_by(SecurityEvent.id.desc())
        .limit(limit)
        .all()
    )


@router.post("/scan")
async def scan_content(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Scan untrusted text or PDF upload via Security Shield without exposing raw secrets."""
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        form = await request.form()
        uploaded = form.get("file")
        source_name = str(form.get("source_name") or "uploaded.pdf")
        if uploaded is not None and hasattr(uploaded, "read"):
            pdf_bytes = await uploaded.read()
            source_name = getattr(uploaded, "filename", None) or source_name
            res = security_shield.scan_pdf_bytes(pdf_bytes, source_name=source_name, db=db)
        else:
            text = str(form.get("text") or "")
            res = security_shield.scan_document(text, source_name=source_name, db=db)
    else:
        body = await request.json()
        text = str(body.get("text") or "")
        source_name = str(body.get("source_name") or "manual_scan")
        res = security_shield.scan_document(text, source_name=source_name, db=db)

    payload = res.to_dict()
    payload["sanitized_preview"] = res.sanitized_text[:400]
    return payload


@router.post("/verify-hmac")
def verify_hmac_envelope(
    payload: HmacVerifyRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Verify Checkpoint HMAC signature and reject tampered or replayed payloads."""
    try:
        verify_checkpoint_response(
            db=db,
            tool_name=payload.tool_name,
            decision=payload.decision,
            data=payload.data,
            envelope=payload.signature,
            consume_nonce=True,
        )
        return {"valid": True, "message": "HMAC signature and nonce verified."}
    except HmacVerificationError as exc:
        db.add(
            SecurityEvent(
                event_type="hmac_violation",
                alert_type="hmac_or_replay_rejected",
                severity="critical",
                source_name=f"api:{payload.tool_name}",
                document_status="rejected",
                quarantine_status="none",
                detection_reasons=[str(exc)],
                blocked=True,
            )
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
