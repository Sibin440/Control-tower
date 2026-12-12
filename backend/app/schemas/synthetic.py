from __future__ import annotations

from datetime import date, datetime
from pydantic import BaseModel, ConfigDict


class SyntheticSummaryResponse(BaseModel):
    """Counts of seeded synthetic records across ClaimGuard tables."""

    users: int
    agents: int
    customers: int
    policies: int
    claims: int
    watchlist_records: int
    is_synthetic_only: bool = True


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_code: str
    full_name: str
    email: str
    phone: str
    dob: date
    synthetic_aadhaar: str
    synthetic_pan: str
    is_synthetic: bool
    kyc_status: str
    risk_tier: str


class PolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    policy_number: str
    customer_id: int
    policy_type: str
    coverage_limit: float
    deductible: float
    premium_amount: float
    status: str
    start_date: date
    end_date: date


class ClaimRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    claim_number: str
    customer_id: int
    policy_id: int
    claim_type: str
    incident_date: date
    claimed_amount: float
    approved_amount: float | None
    description: str
    invoice_number: str
    provider_name: str
    status: str
    fraud_flag: bool
    fraud_score: float
    is_duplicate: bool
    submitted_at: datetime


class WatchlistRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    record_code: str
    full_name: str
    synthetic_pan: str | None
    synthetic_aadhaar: str | None
    list_source: str
    match_reason: str
    severity: str
    is_synthetic: bool
