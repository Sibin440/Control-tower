from __future__ import annotations

import re
from typing import Any, Literal
from pydantic import BaseModel, Field


# Verhoeff checksum tables for deterministic 12-digit Aadhaar validation
_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]

_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]

_VERHOEFF_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def compute_verhoeff_check_digit(partial_digits: str) -> str:
    """Compute the Verhoeff check digit for an 11-digit Aadhaar prefix."""
    c = 0
    for idx, ch in enumerate(reversed(partial_digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[(idx + 1) % 8][int(ch)]]
    return str(_VERHOEFF_INV[c])


def generate_valid_synthetic_aadhaar(seed_11_digits: str) -> str:
    """Generate a synthetic TEST-AADHAAR identifier whose 12 digits pass Verhoeff checksum."""
    digits = re.sub(r"\D", "", seed_11_digits)[:11].ljust(11, "2")
    full_12 = digits + compute_verhoeff_check_digit(digits)
    return f"TEST-AADHAAR-{full_12[:4]}-{full_12[4:8]}-{full_12[8:12]}"


def validate_aadhaar_verhoeff(raw_aadhaar: str) -> tuple[bool, str]:
    """Deterministically validate 12-digit Aadhaar format and Verhoeff checksum."""
    cleaned = re.sub(r"^TEST-AADHAAR-", "", raw_aadhaar.strip(), flags=re.IGNORECASE)
    digits = re.sub(r"[\s\-]", "", cleaned)
    if not re.fullmatch(r"\d{12}", digits):
        return False, "Aadhaar identifier must contain exactly 12 digits."
    if digits[0] in {"0", "1"}:
        return False, "Aadhaar identifier cannot begin with 0 or 1."

    c = 0
    for idx, ch in enumerate(reversed(digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[idx % 8][int(ch)]]
    if c != 0:
        return False, "Aadhaar Verhoeff checksum failed."
    return True, "Aadhaar Verhoeff checksum passed."


def validate_pan_regex(raw_pan: str) -> tuple[bool, str]:
    """Deterministically validate PAN format ([A-Z]{5}[0-9]{4}[A-Z])."""
    cleaned = re.sub(r"^TEST-PAN-", "", raw_pan.strip(), flags=re.IGNORECASE).upper()
    if not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", cleaned):
        return False, "PAN format must match [A-Z]{5}[0-9]{4}[A-Z]."
    return True, "PAN format valid."


class FraudClaimSummaryInput(BaseModel):
    """Minimum claim summary allowed into Fraud Check Agent (strictly no customer PII)."""

    claim_id: int
    claim_number: str = ""
    policy_id: int | None = None
    claim_type: str = ""
    claimed_amount: float = Field(..., ge=0.0)
    invoice_number: str = ""
    provider_name: str = ""
    incident_date: str = ""


class FraudSubgraphOutput(BaseModel):
    """Validated output schema returned by the Fraud Check LangGraph subgraph."""

    claim_id: int
    fraud_alert: bool
    fraud_score: float = Field(..., ge=0.0, le=1.0)
    risk_level: Literal["low", "medium", "high", "critical"]
    signals: list[str] = Field(default_factory=list)
    duplicate_bill_detected: bool = False
    repeated_claims_count: int = 0
    amount_outlier: bool = False
    alert_id: str | None = None
    reasons: list[str] = Field(default_factory=list)
    explanation: str = ""
    shield_validated: bool = True
    audit_event_ids: list[int] = Field(default_factory=list)


class KYCValidationRequest(BaseModel):
    customer_id: int
    submitted_name: str | None = None
    submitted_dob: str | None = None
    submitted_aadhaar: str | None = None
    submitted_pan: str | None = None
    document_text: str = ""


class FraudCheckRequest(BaseModel):
    claim_id: int


class KYCSubgraphOutput(BaseModel):
    """Validated output schema returned by the KYC LangGraph subgraph."""

    customer_id: int
    verified: bool
    high_risk: bool
    risk_level: Literal["low", "medium", "high", "critical"]
    requires_human_review: bool
    kyc_status: str = "pending"
    risk_tier: str = "low"
    watchlist_hit: bool = False
    aadhaar_valid: bool = True
    pan_valid: bool = True
    name_match: bool = True
    dob_match: bool = True
    masked_customer: dict[str, Any] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)
    reason: str = ""
    explanation: str = ""
    shield_validated: bool = True
    audit_event_ids: list[int] = Field(default_factory=list)
