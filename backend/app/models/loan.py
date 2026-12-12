from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.system import Base


class LoanApplication(Base):
    """Online bank loan application processed by LoanGuard multi-agent workflows."""

    __tablename__ = "loan_applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_number: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True, index=True)
    applicant_name: Mapped[str] = mapped_column(String(160), nullable=False)
    applicant_email: Mapped[str] = mapped_column(String(160), nullable=False)
    applicant_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    masked_pan: Mapped[str] = mapped_column(String(64), nullable=False)
    masked_aadhaar: Mapped[str] = mapped_column(String(64), nullable=False)
    employment_type: Mapped[str] = mapped_column(String(48), nullable=False, default="salaried")
    monthly_income: Mapped[float] = mapped_column(Float, nullable=False)
    existing_emi: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    bank_branch: Mapped[str] = mapped_column(String(160), nullable=False)
    loan_type: Mapped[str] = mapped_column(String(48), nullable=False, default="personal_loan")
    requested_amount: Mapped[float] = mapped_column(Float, nullable=False)
    tenure_months: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    purpose: Mapped[str] = mapped_column(Text, nullable=False, default="")
    submitted_documents: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    document_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    document_files: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    workflow_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="legacy_auto")
    applicant_username: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)

    proposed_emi: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    dti_ratio: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="submitted", index=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    document_verification_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    kyc_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    financial_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    eligibility_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    fraud_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    decision_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    verification_report: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    agent_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    agent_reviewer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    agent_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    agent_decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    manager_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    manager_reviewer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    manager_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    manager_decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    task_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    thread_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="claims.analyst")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
