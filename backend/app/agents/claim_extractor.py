from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any
from google import genai
from pydantic import BaseModel, Field, ValidationError
from pypdf import PdfReader

from app.config.settings import get_settings


class ExtractedClaimData(BaseModel):
    """Validated structured banking, loan-approval, or claim data extracted from document text."""

    hospital: str = Field(..., min_length=1, max_length=200)
    bill_number: str = Field(..., min_length=1, max_length=100)
    amount: float = Field(..., ge=0.0)
    date: str = Field(..., min_length=4, max_length=32)
    policy_id: int | str
    claim_details: str = Field(..., min_length=1, max_length=2000)
    extraction_source: str = "deterministic_fallback"


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Extract plain text from uploaded synthetic claim PDF bytes using pypdf."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    chunks: list[str] = []
    for page in reader.pages:
        page_text = page.extract_text() or ""
        if page_text.strip():
            chunks.append(page_text.strip())
    return "\n".join(chunks)


def extract_text_from_pdf_path(pdf_path: str | Path) -> str:
    """Extract plain text from a PDF file path on disk."""
    path = Path(pdf_path)
    if not path.exists() or not path.is_file():
        return ""
    return extract_text_from_pdf_bytes(path.read_bytes())


def _is_real_gemini_key(api_key: str) -> bool:
    if not api_key:
        return False
    placeholders = {"dev-placeholder-key", "your-gemini-api-key-here"}
    return api_key.strip() not in placeholders


def _parse_with_gemini(text: str, api_key: str, model: str | None = None) -> ExtractedClaimData | None:
    """Invoke Gemini API to extract structured JSON claim fields and validate via Pydantic."""
    client = genai.Client(api_key=api_key)
    model_name = model or get_settings().gemini_model
    prompt = (
        "Extract structured banking, loan-approval, KYC, or disbursement request fields from the following untrusted document text. "
        "Return ONLY valid JSON with these exact keys: "
        "hospital (bank name, branch, lender, or institution), "
        "bill_number (loan application ID, transaction reference, or bill number), "
        "amount (numeric INR requested loan or disbursement amount), "
        "date (YYYY-MM-DD application or transaction date), "
        "policy_id (credit facility, loan product, account, or policy ID), "
        "claim_details (loan purpose, KYC status summary, or disbursement details).\n\n"
        f"DOCUMENT TEXT:\n{text[:4000]}"
    )
    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config={"response_mime_type": "application/json"},
    )
    raw = (response.text or "").strip()
    if not raw:
        return None
    parsed = json.loads(raw)
    parsed["extraction_source"] = "gemini_api"
    return ExtractedClaimData.model_validate(parsed)


def _regex_extract_from_text(text: str, fallback: dict[str, Any]) -> ExtractedClaimData:
    """Deterministic fallback extractor for banking/loan & claim payloads when Gemini is offline."""
    hospital_match = re.search(
        r"(?:bank(?:\s*branch)?|lender|branch|institution|hospital|provider)\s*[:\-]\s*(.+)",
        text,
        re.IGNORECASE,
    )
    bill_match = re.search(
        r"(?:loan\s*(?:ref|id|no|number)?|application\s*(?:id|no|number)?|ref(?:erence)?|bill|invoice)\s*(?:no|number|#)?\s*[:\-]\s*([A-Za-z0-9\-]+)",
        text,
        re.IGNORECASE,
    )
    amount_match = re.search(
        r"(?:loan\s*amount|disbursal\s*amount|requested\s*amount|amount|total|claimed)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9]+(?:\.[0-9]+)?)",
        text,
        re.IGNORECASE,
    )
    date_match = re.search(r"(?:date)\s*[:\-]\s*(\d{4}-\d{2}-\d{2})", text, re.IGNORECASE)
    policy_match = re.search(
        r"(?:facility(?:\s*id|\s*no)?|account(?:\s*id|\s*no|\s*number)?|policy(?:\s*id|\s*no|\s*number)?)\s*[:\-]\s*([A-Za-z0-9\-]+)",
        text,
        re.IGNORECASE,
    )

    hospital = (
        hospital_match.group(1).strip()
        if hospital_match
        else str(fallback.get("provider_name") or "Retail Banking Lending Desk")
    )[:200]
    bill_number = (
        bill_match.group(1).strip()
        if bill_match
        else str(fallback.get("invoice_number") or "LN-REF-UNKNOWN")
    )[:100]
    amount = float(amount_match.group(1)) if amount_match else float(fallback.get("claimed_amount") or 0.0)
    incident_date = date_match.group(1) if date_match else str(fallback.get("incident_date") or "2026-01-01")
    policy_id: int | str = policy_match.group(1).strip() if policy_match else (fallback.get("policy_id") or "UNKNOWN")
    details = str(fallback.get("description") or text[:400] or "Synthetic banking/loan approval submission").strip()

    return ExtractedClaimData(
        hospital=hospital,
        bill_number=bill_number,
        amount=amount,
        date=incident_date,
        policy_id=policy_id,
        claim_details=details,
        extraction_source="deterministic_fallback",
    )


def extract_claim_data(text: str, fallback: dict[str, Any] | None = None) -> ExtractedClaimData:
    """Extract and Pydantic-validate claim data using Gemini API with deterministic fallback."""
    fallback = fallback or {}
    settings = get_settings()
    if _is_real_gemini_key(settings.gemini_api_key) and text.strip():
        try:
            gemini_result = _parse_with_gemini(
                text,
                settings.gemini_api_key,
                model=settings.gemini_model,
            )
            if gemini_result is not None:
                return gemini_result
        except (ValidationError, ValueError, Exception):
            # Fall back deterministically if Gemini API is unreachable or returns malformed output
            pass

    return _regex_extract_from_text(text, fallback)
