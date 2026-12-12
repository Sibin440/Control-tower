from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.agents.claim_extractor import _is_real_gemini_key, extract_text_from_pdf_bytes
from app.checkpoint.masking import mask_pii_value
from app.config.settings import get_settings
from app.schemas.subgraphs import validate_pan_regex


def _normalize_pan(raw_pan: str) -> str:
    return re.sub(r"^TEST-PAN-", "", raw_pan.strip(), flags=re.IGNORECASE).upper()


def _normalize_aadhaar(raw_aadhaar: str) -> str:
    cleaned = re.sub(r"^TEST-AADHAAR-", "", raw_aadhaar.strip(), flags=re.IGNORECASE)
    return re.sub(r"[\s\-]", "", cleaned)


def validate_aadhaar_12_digits(raw_aadhaar: str) -> tuple[bool, str, str]:
    """Validate that an Aadhaar number contains exactly 12 numeric digits."""
    digits = _normalize_aadhaar(raw_aadhaar or "")
    if not re.fullmatch(r"\d{12}", digits):
        return (
            False,
            f"Aadhaar number must contain exactly 12 digits (found {len(digits)} digit(s)).",
            digits,
        )
    return True, "Aadhaar contains 12 digits.", digits


def normalize_person_name(name: str | None) -> str:
    """Normalize whitespace and case for exact spelling verification across documents."""
    return re.sub(r"\s+", " ", (name or "").strip()).casefold()


class OcrDocumentFields(BaseModel):
    """Structured OCR fields extracted from a single submitted loan document."""

    doc_type: str = Field(default="Unknown")
    applicant_name: str | None = None
    pan_number: str | None = None
    aadhaar_number: str | None = None
    monthly_income: float | None = None
    bank_name: str | None = None
    ocr_text: str = ""
    ocr_engine: str = "deterministic_ocr"
    confidence: float = 0.85


def _extract_ocr_with_gemini_bytes(
    file_bytes: bytes,
    mime_type: str,
    expected_doc_type: str,
) -> OcrDocumentFields | None:
    """Use Gemini multimodal Vision OCR to read PDFs or images (PNG/JPG/WEBP)."""
    settings = get_settings()
    if not _is_real_gemini_key(settings.gemini_api_key) or not file_bytes:
        return None
    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        prompt = (
            f"You are a bank KYC and loan document OCR engine. Expected document type: {expected_doc_type}. "
            "Extract text and structured fields from this document and return ONLY valid JSON with keys: "
            "doc_type (PAN, Aadhaar, Salary Slip, Bank Statement, or Unknown), "
            "applicant_name (string or null), "
            "pan_number (string or null), "
            "aadhaar_number (string or null), "
            "monthly_income (number in INR or null), "
            "bank_name (string or null), "
            "ocr_text (concise extracted plain text summary, max 800 chars), "
            "confidence (float 0.0 to 1.0)."
        )
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=[
                types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                prompt,
            ],
            config={"response_mime_type": "application/json"},
        )
        raw = (response.text or "").strip()
        if not raw:
            return None
        parsed = json.loads(raw)
        parsed["ocr_engine"] = "gemini_vision_ocr"
        return OcrDocumentFields.model_validate(parsed)
    except Exception:
        return None


def _parse_ocr_text_deterministically(text: str, expected_doc_type: str) -> OcrDocumentFields:
    """Deterministic regex OCR parser for text extracted from PDFs, text files, or notes."""
    clean = (text or "").strip()
    lower = clean.lower()

    detected = expected_doc_type
    if expected_doc_type in {"", "Combined", "Unknown"}:
        if any(k in lower for k in ["pan", "permanent account", "income tax"]):
            detected = "PAN"
        elif any(k in lower for k in ["aadhaar", "uidai"]):
            detected = "Aadhaar"
        elif any(k in lower for k in ["salary", "payslip", "net pay", "gross pay", "ctc"]):
            detected = "Salary Slip"
        elif any(k in lower for k in ["bank statement", "account summary", "ifsc", "closing balance"]):
            detected = "Bank Statement"

    name_match = re.search(
        r"(?:applicant(?:\s*name)?|employee(?:\s*name)?|account\s*holder|name)\s*[:\-]\s*([A-Za-z][A-Za-z\s\.]{1,80})",
        clean,
        re.IGNORECASE,
    )
    pan_match = re.search(
        r"(?:TEST-PAN-[A-Z]{5}[0-9]{4}[A-Z]|[A-Z]{5}[0-9]{4}[A-Z])",
        clean,
        re.IGNORECASE,
    )
    aadhaar_match = re.search(
        r"(?:aadhaar(?:\s*(?:no|number|id))?\s*[:\-]\s*([^\r\n]{4,40})|TEST-AADHAAR-[0-9\-]{6,22}|(?:\b[0-9]{4}[\s\-]?[0-9]{4}[\s\-]?[0-9]{4}\b))",
        clean,
        re.IGNORECASE,
    )
    income_match = re.search(
        r"(?:monthly\s*(?:salary|income)|net\s*(?:salary|pay)|salary|gross\s*pay)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9,]+(?:\.[0-9]+)?)",
        clean,
        re.IGNORECASE,
    )
    bank_match = re.search(
        r"(?:bank(?:\s*name|\s*branch)?|employer)\s*[:\-]\s*([A-Za-z0-9\s&\.\-]{2,80})",
        clean,
        re.IGNORECASE,
    )

    monthly_income: float | None = None
    if income_match:
        try:
            monthly_income = float(income_match.group(1).replace(",", ""))
        except ValueError:
            monthly_income = None

    raw_aadhaar_val = (
        (aadhaar_match.group(1) or aadhaar_match.group(0)).split("|")[0].strip()
        if aadhaar_match
        else None
    )

    return OcrDocumentFields(
        doc_type=detected or "Unknown",
        applicant_name=name_match.group(1).strip().splitlines()[0] if name_match else None,
        pan_number=pan_match.group(0).strip().upper() if pan_match else None,
        aadhaar_number=raw_aadhaar_val,
        monthly_income=monthly_income,
        bank_name=bank_match.group(1).strip().splitlines()[0] if bank_match else None,
        ocr_text=clean[:1000],
        ocr_engine="pypdf_deterministic_ocr" if clean else "metadata_only",
        confidence=0.92 if clean else 0.65,
    )


def _extract_bytes_ocr(
    raw_bytes: bytes,
    filename: str,
    mime_type: str,
    doc_type: str,
) -> OcrDocumentFields:
    """Run PDF text extraction, Gemini Vision OCR, or deterministic OCR on raw uploaded bytes."""
    if not raw_bytes:
        return OcrDocumentFields(doc_type=doc_type, ocr_engine="empty_file", confidence=0.0)

    suffix = Path(filename or "").suffix.lower()
    mtype = (mime_type or "application/octet-stream").lower()

    # 1. PDF extraction first, falling back to Gemini Vision OCR for scanned PDFs
    if mtype == "application/pdf" or suffix == ".pdf":
        extracted_text = ""
        try:
            extracted_text = extract_text_from_pdf_bytes(raw_bytes)
        except Exception:
            extracted_text = ""
        if not extracted_text.strip():
            decoded = raw_bytes.decode("utf-8", errors="ignore")
            if "applicant" in decoded.lower() or "pan" in decoded.lower() or "salary" in decoded.lower() or "aadhaar" in decoded.lower():
                extracted_text = decoded
            else:
                vision_res = _extract_ocr_with_gemini_bytes(raw_bytes, "application/pdf", doc_type)
                if vision_res is not None:
                    return vision_res
        return _parse_ocr_text_deterministically(extracted_text, doc_type)

    # 2. Image OCR (PNG, JPG, JPEG, WEBP) via Gemini Vision OCR
    if mtype.startswith("image/") or suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        img_mime = mtype if mtype.startswith("image/") else f"image/{suffix.lstrip('.')}"
        if img_mime == "image/jpg":
            img_mime = "image/jpeg"
        vision_res = _extract_ocr_with_gemini_bytes(raw_bytes, img_mime, doc_type)
        if vision_res is not None:
            return vision_res
        decoded = raw_bytes.decode("utf-8", errors="ignore")
        parsed = _parse_ocr_text_deterministically(decoded, doc_type)
        parsed.ocr_engine = "image_uploaded_offline_ocr"
        parsed.confidence = 0.7 if not decoded.strip() else 0.82
        return parsed

    # 3. Plain text / other document
    decoded = raw_bytes.decode("utf-8", errors="ignore")
    return _parse_ocr_text_deterministically(decoded, doc_type)


def _extract_single_file_ocr(file_meta: dict[str, Any]) -> OcrDocumentFields:
    """Run PDF text extraction or Gemini Vision OCR for a saved document file."""
    doc_type = str(file_meta.get("doc_type") or "Unknown")
    stored_path = str(file_meta.get("stored_path") or "")
    mime_type = str(file_meta.get("mime_type") or "application/octet-stream").lower()
    filename = str(file_meta.get("filename") or stored_path)

    path = Path(stored_path) if stored_path else None
    if path is None or not path.exists() or not path.is_file():
        return OcrDocumentFields(doc_type=doc_type, ocr_engine="missing_file", confidence=0.0)

    return _extract_bytes_ocr(path.read_bytes(), filename, mime_type, doc_type)


def extract_and_verify_loan_documents(
    *,
    applicant_name: str,
    declared_pan_tail: str,
    declared_aadhaar_tail: str,
    declared_monthly_income: float,
    submitted_documents: list[str],
    document_files: list[dict[str, Any]] | None,
    document_text: str,
    required_documents: list[str],
    shield_blocked: bool,
    shield_findings: list[str],
) -> dict[str, Any]:
    """
    Perform AI + OCR extraction across uploaded documents & notes and compare against
    the loan application data and required document checklist.
    Raw PAN/Aadhaar numbers are masked before persisting in any report.
    """
    files = list(document_files or [])
    per_doc_reports: list[dict[str, Any]] = []
    combined_ocr_chunks: list[str] = []
    mismatches: list[str] = []
    missing_information: list[str] = []
    detected_docs: list[str] = list(submitted_documents or [])
    ocr_engines_used: set[str] = set()

    if document_text.strip():
        combined_ocr_chunks.append(document_text.strip())
        notes_ocr = _parse_ocr_text_deterministically(document_text, "Combined")
        ocr_engines_used.add(notes_ocr.ocr_engine)
        if notes_ocr.doc_type != "Unknown" and notes_ocr.doc_type not in detected_docs:
            detected_docs.append(notes_ocr.doc_type)

    # Check explicit keyword detection in combined text as well
    lower_notes = (document_text or "").lower()
    for doc_label, keywords in [
        ("PAN", ["pan", "permanent account"]),
        ("Aadhaar", ["aadhaar", "uidai"]),
        ("Salary Slip", ["salary", "payslip", "ctc", "income"]),
        ("Bank Statement", ["bank statement", "account summary", "ifsc", "balance"]),
    ]:
        if any(k in lower_notes for k in keywords) and doc_label not in detected_docs:
            detected_docs.append(doc_label)

    # Process each uploaded file
    uploaded_by_type: dict[str, list[dict[str, Any]]] = {}
    for fmeta in files:
        dtype = str(fmeta.get("doc_type") or "Combined")
        ocr_fields = _extract_single_file_ocr(fmeta)
        ocr_engines_used.add(ocr_fields.ocr_engine)
        if ocr_fields.ocr_text:
            combined_ocr_chunks.append(ocr_fields.ocr_text)

        resolved_type = ocr_fields.doc_type if ocr_fields.doc_type != "Unknown" else dtype
        if resolved_type and resolved_type != "Combined" and resolved_type not in detected_docs:
            detected_docs.append(resolved_type)

        doc_mismatches: list[str] = []
        if ocr_fields.ocr_engine in {"empty_file", "missing_file"}:
            doc_mismatches.append(f"{dtype} file '{fmeta.get('filename')}' is empty or unreadable.")
            missing_information.append(f"Unreadable or empty file for {dtype}.")
        else:
            if ocr_fields.applicant_name:
                if normalize_person_name(ocr_fields.applicant_name) != normalize_person_name(applicant_name):
                    msg = (
                        f"{resolved_type} name spelling mismatch: document shows '{ocr_fields.applicant_name}' "
                        f"vs application '{applicant_name}'."
                    )
                    doc_mismatches.append(msg)
                    mismatches.append(msg)

            if ocr_fields.pan_number and declared_pan_tail:
                norm_ocr_pan = _normalize_pan(ocr_fields.pan_number)
                if norm_ocr_pan[-4:] != declared_pan_tail[-4:]:
                    msg = (
                        f"{resolved_type} PAN mismatch: document ending in '****{norm_ocr_pan[-4:]}' "
                        f"does not match declared PAN '****{declared_pan_tail[-4:]}'."
                    )
                    doc_mismatches.append(msg)
                    mismatches.append(msg)

            if ocr_fields.aadhaar_number and declared_aadhaar_tail:
                aadhaar_12_ok, aadhaar_12_msg, norm_ocr_aadhaar = validate_aadhaar_12_digits(
                    ocr_fields.aadhaar_number
                )
                if not aadhaar_12_ok:
                    msg = f"{resolved_type} invalid Aadhaar: {aadhaar_12_msg}"
                    doc_mismatches.append(msg)
                    mismatches.append(msg)
                elif norm_ocr_aadhaar[-4:] != declared_aadhaar_tail[-4:]:
                    msg = (
                        f"{resolved_type} Aadhaar mismatch: document ending in '****{norm_ocr_aadhaar[-4:]}' "
                        f"does not match declared Aadhaar '****{declared_aadhaar_tail[-4:]}'."
                    )
                    doc_mismatches.append(msg)
                    mismatches.append(msg)

            if ocr_fields.monthly_income is not None and declared_monthly_income > 0:
                diff_ratio = abs(ocr_fields.monthly_income - declared_monthly_income) / declared_monthly_income
                if diff_ratio > 0.20:
                    msg = (
                        f"{resolved_type} monthly income mismatch: OCR detected INR {ocr_fields.monthly_income:,.0f} "
                        f"vs declared INR {declared_monthly_income:,.0f}."
                    )
                    doc_mismatches.append(msg)
                    mismatches.append(msg)

        entry = {
            "doc_type": resolved_type,
            "filename": fmeta.get("filename"),
            "uploaded": True,
            "ocr_engine": ocr_fields.ocr_engine,
            "confidence": ocr_fields.confidence,
            "match_status": "mismatch" if doc_mismatches else "matched",
            "extracted_fields": {
                "applicant_name": ocr_fields.applicant_name,
                "masked_pan": str(mask_pii_value("synthetic_pan", ocr_fields.pan_number))
                if ocr_fields.pan_number
                else None,
                "masked_aadhaar": str(mask_pii_value("synthetic_aadhaar", ocr_fields.aadhaar_number))
                if ocr_fields.aadhaar_number
                else None,
                "monthly_income": ocr_fields.monthly_income,
                "bank_name": ocr_fields.bank_name,
            },
            "findings": doc_mismatches,
        }
        per_doc_reports.append(entry)
        uploaded_by_type.setdefault(resolved_type, []).append(entry)

    # Also cross-check free-form document_text if no individual files flagged it yet
    if document_text.strip():
        notes_ocr = _parse_ocr_text_deterministically(document_text, "Combined")
        if notes_ocr.applicant_name:
            if normalize_person_name(notes_ocr.applicant_name) != normalize_person_name(applicant_name):
                msg = (
                    f"Document text name spelling mismatch: found '{notes_ocr.applicant_name}' "
                    f"vs declared '{applicant_name}'."
                )
                if msg not in mismatches:
                    mismatches.append(msg)
        if notes_ocr.pan_number and declared_pan_tail:
            norm_ocr_pan = _normalize_pan(notes_ocr.pan_number)
            if norm_ocr_pan[-4:] != declared_pan_tail[-4:]:
                msg = (
                    f"Document text PAN mismatch: '****{norm_ocr_pan[-4:]}' "
                    f"vs declared '****{declared_pan_tail[-4:]}'."
                )
                if msg not in mismatches:
                    mismatches.append(msg)
        if notes_ocr.aadhaar_number and declared_aadhaar_tail:
            aadhaar_12_ok, aadhaar_12_msg, norm_ocr_aadhaar = validate_aadhaar_12_digits(
                notes_ocr.aadhaar_number
            )
            if not aadhaar_12_ok:
                msg = f"Document text invalid Aadhaar: {aadhaar_12_msg}"
                if msg not in mismatches:
                    mismatches.append(msg)
            elif norm_ocr_aadhaar[-4:] != declared_aadhaar_tail[-4:]:
                msg = (
                    f"Document text Aadhaar mismatch: '****{norm_ocr_aadhaar[-4:]}' "
                    f"vs declared '****{declared_aadhaar_tail[-4:]}'."
                )
                if msg not in mismatches:
                    mismatches.append(msg)
        if notes_ocr.monthly_income is not None and declared_monthly_income > 0:
            diff_ratio = abs(notes_ocr.monthly_income - declared_monthly_income) / declared_monthly_income
            if diff_ratio > 0.20:
                msg = (
                    f"Salary/Income mismatch in document text: OCR INR {notes_ocr.monthly_income:,.0f} "
                    f"vs declared INR {declared_monthly_income:,.0f}."
                )
                if msg not in mismatches:
                    mismatches.append(msg)

    # Required documents completeness check
    missing_docs = [d for d in required_documents if d not in detected_docs]
    for mdoc in missing_docs:
        missing_information.append(f"Missing required document: {mdoc}.")
        if mdoc not in uploaded_by_type:
            per_doc_reports.append(
                {
                    "doc_type": mdoc,
                    "filename": None,
                    "uploaded": False,
                    "ocr_engine": "not_submitted",
                    "confidence": 0.0,
                    "match_status": "missing",
                    "extracted_fields": {},
                    "findings": [f"Required document '{mdoc}' was not submitted."],
                }
            )

    # Include declared docs that didn't have separate uploaded files
    for ddoc in detected_docs:
        if ddoc not in uploaded_by_type and ddoc not in missing_docs:
            per_doc_reports.append(
                {
                    "doc_type": ddoc,
                    "filename": None,
                    "uploaded": True,
                    "ocr_engine": "declared_or_text_ocr",
                    "confidence": 0.85,
                    "match_status": "matched",
                    "extracted_fields": {},
                    "findings": [],
                }
            )

    if shield_blocked:
        mismatches.extend(shield_findings or ["Security Shield blocked suspicious document content."])

    return {
        "verified": (not shield_blocked) and len(missing_docs) == 0 and len(mismatches) == 0,
        "blocked": shield_blocked,
        "detected_documents": detected_docs,
        "missing_documents": missing_docs,
        "mismatches": mismatches,
        "missing_information": missing_information,
        "documents": per_doc_reports,
        "ocr_engines": sorted(ocr_engines_used) if ocr_engines_used else ["deterministic_ocr"],
        "combined_ocr_text": "\n".join(combined_ocr_chunks),
        "shield_findings": shield_findings,
    }


def build_final_verification_report(
    *,
    doc_result: dict[str, Any],
    kyc_result: dict[str, Any],
    financial_result: dict[str, Any],
    fraud_result: dict[str, Any],
    eligibility_result: dict[str, Any],
    monthly_income: float,
    requested_amount: float,
    rules: dict[str, Any],
) -> dict[str, Any]:
    """Assemble the unified Verification Report for Applicant, Loan Agent, and Bank Manager."""
    mismatches = list(doc_result.get("mismatches") or [])
    missing_information = list(doc_result.get("missing_information") or [])
    policy_violations: list[str] = []

    min_income = float(rules.get("min_monthly_income", 15000.0))
    max_dti = float(rules.get("max_dti_ratio", 0.55))
    auto_max_loan = float(rules.get("auto_approve_max_loan_amount", 100000.0))
    dti = float(financial_result.get("dti_ratio", 0.0))

    if not kyc_result.get("pan_valid", True):
        policy_violations.append("PAN format validation failed.")
    if not kyc_result.get("aadhaar_valid", True):
        policy_violations.append("Aadhaar Verhoeff checksum validation failed.")
    if kyc_result.get("watchlist_hit"):
        policy_violations.append(
            f"Watchlist match detected: {', '.join(kyc_result.get('watchlist_matches') or [])}."
        )
    if not kyc_result.get("name_match", True):
        msg = "Applicant name mismatch across KYC documents."
        if msg not in mismatches:
            mismatches.append(msg)

    if monthly_income < min_income:
        policy_violations.append(
            f"Monthly income INR {monthly_income:,.0f} is below minimum bank policy INR {min_income:,.0f}."
        )
    if dti > max_dti:
        policy_violations.append(
            f"Debt-to-Income ratio {dti * 100:.1f}% exceeds maximum bank threshold {max_dti * 100:.0f}%."
        )
    if requested_amount > auto_max_loan:
        policy_violations.append(
            f"Requested loan INR {requested_amount:,.0f} exceeds standard policy ceiling INR {auto_max_loan:,.0f}."
        )
    if fraud_result.get("fraud_alert"):
        policy_violations.append(
            "Fraud screening alert: " + "; ".join(fraud_result.get("reasons") or ["Risk signals detected"])
        )
    if doc_result.get("blocked"):
        policy_violations.append("Security Shield flagged prompt injection or suspicious document payload.")

    eligibility_checks = [
        {
            "rule": "Required Documents Complete",
            "policy_limit": ", ".join(rules.get("required_documents", ["PAN", "Aadhaar", "Salary Slip", "Bank Statement"])),
            "actual_value": f"Missing: {', '.join(doc_result.get('missing_documents') or []) or 'None'}",
            "passed": len(doc_result.get("missing_documents") or []) == 0,
            "category": "documents",
        },
        {
            "rule": "OCR Cross-Document Consistency",
            "policy_limit": "Name, PAN, Aadhaar & Income match application",
            "actual_value": "Matched" if len(mismatches) == 0 else f"{len(mismatches)} mismatch(es)",
            "passed": len(mismatches) == 0,
            "category": "ocr_verification",
        },
        {
            "rule": "KYC Identity & Watchlist",
            "policy_limit": "Valid PAN + Aadhaar Verhoeff + Clear Watchlist",
            "actual_value": "Verified" if kyc_result.get("verified") else "Flagged",
            "passed": bool(kyc_result.get("verified")),
            "category": "kyc",
        },
        {
            "rule": "Minimum Monthly Income",
            "policy_limit": f">= INR {min_income:,.0f}",
            "actual_value": f"INR {monthly_income:,.0f}",
            "passed": monthly_income >= min_income,
            "category": "policy",
        },
        {
            "rule": "Debt-to-Income (DTI) Ratio",
            "policy_limit": f"<= {max_dti * 100:.0f}%",
            "actual_value": f"{dti * 100:.1f}%",
            "passed": dti <= max_dti,
            "category": "policy",
        },
        {
            "rule": "Standard Loan Amount Ceiling",
            "policy_limit": f"<= INR {auto_max_loan:,.0f}",
            "actual_value": f"INR {requested_amount:,.0f}",
            "passed": requested_amount <= auto_max_loan,
            "category": "policy",
        },
        {
            "rule": "Fraud & Duplicate Screening",
            "policy_limit": "No duplicate PAN or fraud signals",
            "actual_value": "Clean" if not fraud_result.get("fraud_alert") else "Flagged",
            "passed": not bool(fraud_result.get("fraud_alert")),
            "category": "fraud",
        },
    ]

    all_requirements_met = (
        len(mismatches) == 0
        and len(missing_information) == 0
        and len(policy_violations) == 0
    )

    if all_requirements_met:
        summary = (
            "All submitted documents, AI/OCR checks, KYC verification, and bank eligibility "
            "policies passed. Eligible for Loan Agent approval."
        )
    else:
        total_issues = len(mismatches) + len(missing_information) + len(policy_violations)
        summary = (
            f"Detected {total_issues} verification issue(s) "
            f"({len(mismatches)} mismatch, {len(missing_information)} missing info, "
            f"{len(policy_violations)} policy violation). Loan Agent should reject at their level "
            "and forward to the Bank Manager for further auditing."
        )

    return {
        "overall_status": "matched" if all_requirements_met else "issues_detected",
        "all_requirements_met": all_requirements_met,
        "recommended_agent_action": "approve" if all_requirements_met else "reject_and_escalate",
        "ocr_engines": doc_result.get("ocr_engines", ["deterministic_ocr"]),
        "documents": doc_result.get("documents", []),
        "mismatches": mismatches,
        "missing_information": missing_information,
        "policy_violations": policy_violations,
        "eligibility_checks": eligibility_checks,
        "eligibility_recommendation": eligibility_result.get("recommendation"),
        "summary": summary,
    }


def prevalidate_loan_submission(
    *,
    applicant_name: str,
    pan_number: str,
    aadhaar_number: str,
    document_files: list[dict[str, Any]] | None,
    document_text: str,
) -> dict[str, Any]:
    """
    Gatekeeper validation before creating a loan application:
    1. Declared Aadhaar must contain exactly 12 digits (and any Aadhaar in documents must also be 12 digits and match).
    2. Declared PAN must match PAN format (and any PAN in documents must match).
    3. Applicant name spelling must match identically across the form and all uploaded documents (PAN, Aadhaar, Salary Slip, Bank Statement, notes).
    If any of these fail, the applicant cannot apply for the loan.
    """
    errors: list[str] = []
    aadhaar_ok, aadhaar_msg, declared_aadhaar_digits = validate_aadhaar_12_digits(aadhaar_number)
    if not aadhaar_ok:
        errors.append(aadhaar_msg)

    pan_ok, pan_msg = validate_pan_regex(pan_number)
    if not pan_ok:
        errors.append(pan_msg)

    declared_norm_name = normalize_person_name(applicant_name)
    declared_norm_pan = _normalize_pan(pan_number)
    seen_doc_names: list[tuple[str, str]] = []

    def _check_fields(source_label: str, fields: OcrDocumentFields) -> None:
        if fields.applicant_name:
            seen_doc_names.append((source_label, fields.applicant_name))
            if normalize_person_name(fields.applicant_name) != declared_norm_name:
                errors.append(
                    f"Name spelling mismatch in {source_label}: '{fields.applicant_name}' "
                    f"does not match applicant name '{applicant_name}'."
                )
        if fields.aadhaar_number:
            doc_ok, doc_msg, doc_digits = validate_aadhaar_12_digits(fields.aadhaar_number)
            if not doc_ok:
                errors.append(f"Invalid Aadhaar in {source_label}: {doc_msg}")
            elif aadhaar_ok and doc_digits != declared_aadhaar_digits:
                errors.append(
                    f"Aadhaar mismatch in {source_label}: ending in '****{doc_digits[-4:]}' "
                    f"does not match declared Aadhaar '****{declared_aadhaar_digits[-4:]}'."
                )
        if fields.pan_number:
            doc_pan = _normalize_pan(fields.pan_number)
            if pan_ok and doc_pan != declared_norm_pan:
                errors.append(
                    f"PAN mismatch in {source_label}: ending in '****{doc_pan[-4:]}' "
                    f"does not match declared PAN '****{declared_norm_pan[-4:]}'."
                )

    for fmeta in list(document_files or []):
        dtype = str(fmeta.get("doc_type") or fmeta.get("filename") or "Uploaded Document")
        fields = _extract_single_file_ocr(fmeta)
        _check_fields(dtype, fields)

    if document_text.strip():
        notes_fields = _parse_ocr_text_deterministically(document_text, "Document Notes")
        _check_fields("Document Notes", notes_fields)

    if len(seen_doc_names) >= 2:
        unique_norm_names = {normalize_person_name(val) for _, val in seen_doc_names}
        if len(unique_norm_names) > 1:
            summary_pairs = ", ".join(f"{src}: '{val}'" for src, val in seen_doc_names)
            msg = f"All documents must contain the same name spelling ({summary_pairs})."
            if msg not in errors:
                errors.append(msg)

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "aadhaar_12_digit_valid": aadhaar_ok,
        "pan_format_valid": pan_ok,
        "checked_documents": [src for src, _ in seen_doc_names],
    }


def extract_and_prevalidate_documents(
    *,
    uploaded_blobs: list[dict[str, Any]],
    entered_fields: dict[str, Any],
    rules: dict[str, Any],
) -> dict[str, Any]:
    """
    Run OCR/AI extraction on uploaded documents in memory, auto-populate missing applicant
    fields, and validate extracted info against entered fields and bank loan policies.
    """
    per_document: list[dict[str, Any]] = []
    detected_documents: list[str] = [
        str(d).strip()
        for d in (entered_fields.get("submitted_documents") or [])
        if str(d).strip()
    ]

    extracted_name: str | None = None
    extracted_pan: str | None = None
    extracted_aadhaar: str | None = None
    extracted_income: float | None = None
    extracted_bank: str | None = None
    ocr_texts: list[str] = []

    seen_names: list[tuple[str, str]] = []
    seen_pans: list[tuple[str, str]] = []
    seen_aadhaars: list[tuple[str, str]] = []
    seen_incomes: list[tuple[str, float]] = []

    invalid_documents: list[str] = []
    mismatches: list[str] = []
    missing_information: list[str] = []
    policy_warnings: list[str] = []

    for blob in uploaded_blobs:
        doc_type = str(blob.get("doc_type") or "Combined")
        filename = str(blob.get("filename") or f"{doc_type}.pdf")
        mime_type = str(blob.get("mime_type") or "application/octet-stream")
        raw_bytes = bytes(blob.get("bytes") or b"")

        fields = _extract_bytes_ocr(raw_bytes, filename, mime_type, doc_type)
        resolved_type = fields.doc_type if fields.doc_type != "Unknown" else doc_type
        if resolved_type and resolved_type != "Combined" and resolved_type not in detected_documents:
            detected_documents.append(resolved_type)

        doc_issues: list[str] = []
        if fields.ocr_engine in {"empty_file", "missing_file"}:
            msg = f"{resolved_type} file '{filename}' is empty or unreadable."
            doc_issues.append(msg)
            invalid_documents.append(msg)

        if fields.ocr_text:
            ocr_texts.append(f"[{resolved_type}] {fields.ocr_text[:300]}")
            lower = fields.ocr_text.lower()
            for lbl, kws in [
                ("PAN", ["pan", "permanent account"]),
                ("Aadhaar", ["aadhaar", "uidai"]),
                ("Salary Slip", ["salary", "payslip", "ctc", "income"]),
                ("Bank Statement", ["bank statement", "account summary", "ifsc", "balance"]),
            ]:
                if any(k in lower for k in kws) and lbl not in detected_documents:
                    detected_documents.append(lbl)

        if fields.applicant_name:
            seen_names.append((resolved_type, fields.applicant_name))
            if extracted_name is None:
                extracted_name = fields.applicant_name
        if fields.pan_number:
            seen_pans.append((resolved_type, fields.pan_number))
            if extracted_pan is None:
                extracted_pan = fields.pan_number
        if fields.aadhaar_number:
            seen_aadhaars.append((resolved_type, fields.aadhaar_number))
            a_ok, a_msg, a_digits = validate_aadhaar_12_digits(fields.aadhaar_number)
            if not a_ok:
                msg = f"Invalid Aadhaar in {resolved_type} ({filename}): {a_msg}"
                doc_issues.append(msg)
                invalid_documents.append(msg)
            elif extracted_aadhaar is None:
                extracted_aadhaar = a_digits
        if fields.monthly_income is not None:
            seen_incomes.append((resolved_type, fields.monthly_income))
            if extracted_income is None:
                extracted_income = fields.monthly_income
        if fields.bank_name and extracted_bank is None:
            extracted_bank = fields.bank_name

        per_document.append(
            {
                "doc_type": resolved_type,
                "filename": filename,
                "ocr_engine": fields.ocr_engine,
                "confidence": fields.confidence,
                "valid": len(doc_issues) == 0,
                "extracted_fields": {
                    "applicant_name": fields.applicant_name,
                    "pan_number": fields.pan_number,
                    "aadhaar_number": fields.aadhaar_number,
                    "monthly_income": fields.monthly_income,
                    "bank_name": fields.bank_name,
                },
                "issues": doc_issues,
            }
        )

    # Check document text notes as well
    notes_text = str(entered_fields.get("document_text") or "").strip()
    if notes_text:
        notes_fields = _parse_ocr_text_deterministically(notes_text, "Document Notes")
        if notes_fields.applicant_name:
            seen_names.append(("Document Notes", notes_fields.applicant_name))
            if extracted_name is None:
                extracted_name = notes_fields.applicant_name
        if notes_fields.pan_number:
            seen_pans.append(("Document Notes", notes_fields.pan_number))
            if extracted_pan is None:
                extracted_pan = notes_fields.pan_number
        if notes_fields.aadhaar_number:
            seen_aadhaars.append(("Document Notes", notes_fields.aadhaar_number))
            a_ok, a_msg, a_digits = validate_aadhaar_12_digits(notes_fields.aadhaar_number)
            if not a_ok:
                invalid_documents.append(f"Invalid Aadhaar in Document Notes: {a_msg}")
            elif extracted_aadhaar is None:
                extracted_aadhaar = a_digits
        if notes_fields.monthly_income is not None and extracted_income is None:
            extracted_income = notes_fields.monthly_income

    # Determine effective values (entered takes precedence for validation, extracted auto-fills empty)
    entered_name = str(entered_fields.get("applicant_name") or "").strip()
    entered_pan = str(entered_fields.get("pan_number") or "").strip()
    entered_aadhaar = str(entered_fields.get("aadhaar_number") or "").strip()
    entered_income_raw = entered_fields.get("monthly_income")
    entered_income = (
        float(entered_income_raw)
        if entered_income_raw not in (None, "", "null")
        else None
    )
    entered_emi_raw = entered_fields.get("existing_emi")
    entered_emi = (
        float(entered_emi_raw) if entered_emi_raw not in (None, "", "null") else 0.0
    )
    entered_amount_raw = entered_fields.get("requested_amount")
    entered_amount = (
        float(entered_amount_raw)
        if entered_amount_raw not in (None, "", "null")
        else None
    )
    entered_tenure_raw = entered_fields.get("tenure_months")
    entered_tenure = (
        int(entered_tenure_raw)
        if entered_tenure_raw not in (None, "", "null")
        else 24
    )

    effective_name = entered_name or (extracted_name or "")
    effective_pan = entered_pan or (extracted_pan or "")
    effective_aadhaar = entered_aadhaar or (extracted_aadhaar or "")
    effective_income = entered_income if entered_income is not None else extracted_income

    # 1. Name spelling consistency across documents & entered name
    if len(seen_names) >= 2:
        unique_names = {normalize_person_name(val) for _, val in seen_names}
        if len(unique_names) > 1:
            pairs = ", ".join(f"{src}: '{val}'" for src, val in seen_names)
            mismatches.append(
                f"Name spelling mismatch across documents ({pairs}). All documents must have the exact same spelling."
            )
    if entered_name:
        for src, doc_name in seen_names:
            if normalize_person_name(doc_name) != normalize_person_name(entered_name):
                msg = (
                    f"Name spelling mismatch in {src}: document shows '{doc_name}' "
                    f"vs entered '{entered_name}'."
                )
                if msg not in mismatches:
                    mismatches.append(msg)

    # 2. Aadhaar 12-digit & cross-document consistency
    if not effective_aadhaar:
        missing_information.append("Aadhaar number (12 digits) is missing.")
    else:
        a_ok, a_msg, a_digits = validate_aadhaar_12_digits(effective_aadhaar)
        if not a_ok:
            invalid_documents.append(a_msg)
        else:
            for src, doc_a in seen_aadhaars:
                d_ok, _, d_digits = validate_aadhaar_12_digits(doc_a)
                if d_ok and d_digits != a_digits:
                    mismatches.append(
                        f"Aadhaar mismatch in {src}: '****{d_digits[-4:]}' does not match '****{a_digits[-4:]}'."
                    )

    # 3. PAN format & cross-document consistency
    if not effective_pan:
        missing_information.append("PAN number is missing.")
    else:
        p_ok, p_msg = validate_pan_regex(effective_pan)
        if not p_ok:
            invalid_documents.append(p_msg)
        else:
            norm_p = _normalize_pan(effective_pan)
            for src, doc_p in seen_pans:
                if _normalize_pan(doc_p) != norm_p:
                    mismatches.append(
                        f"PAN mismatch in {src}: '****{_normalize_pan(doc_p)[-4:]}' does not match '****{norm_p[-4:]}'."
                    )

    # 4. Salary / income mismatch check
    if effective_income is None:
        missing_information.append("Monthly income is missing.")
    elif entered_income is not None and entered_income > 0:
        for src, doc_inc in seen_incomes:
            if abs(doc_inc - entered_income) / entered_income > 0.20:
                mismatches.append(
                    f"Monthly income mismatch in {src}: OCR INR {doc_inc:,.0f} vs entered INR {entered_income:,.0f}."
                )

    if not effective_name:
        missing_information.append("Applicant full name is missing.")
    if entered_amount is None or entered_amount <= 0:
        missing_information.append("Requested loan amount is missing.")

    # 5. Required documents check
    required_docs = list(
        rules.get("required_documents", ["PAN", "Aadhaar", "Salary Slip", "Bank Statement"])
    )
    missing_docs = [d for d in required_docs if d not in detected_documents]
    for mdoc in missing_docs:
        missing_information.append(f"Missing required document: {mdoc}.")

    # 6. Predefined bank policy criteria checks
    min_income = float(rules.get("min_monthly_income", 15000.0))
    max_dti = float(rules.get("max_dti_ratio", 0.55))
    auto_max_loan = float(rules.get("auto_approve_max_loan_amount", 100000.0))
    rate = float(rules.get("annual_interest_rate_percent", 11.5))

    proposed_emi = 0.0
    dti_ratio = 0.0
    if entered_amount and entered_amount > 0 and entered_tenure > 0:
        mr = (rate / 100.0) / 12.0
        factor = (1.0 + mr) ** entered_tenure
        proposed_emi = round(entered_amount * mr * factor / (factor - 1.0), 2)
    if effective_income and effective_income > 0:
        dti_ratio = round((entered_emi + proposed_emi) / effective_income, 4)

    if effective_income is not None and effective_income < min_income:
        policy_warnings.append(
            f"Monthly income INR {effective_income:,.0f} is below bank minimum INR {min_income:,.0f}."
        )
    if effective_income and dti_ratio > max_dti:
        policy_warnings.append(
            f"Estimated DTI {dti_ratio * 100:.1f}% exceeds standard {max_dti * 100:.0f}% policy limit."
        )
    if entered_amount and entered_amount > auto_max_loan:
        policy_warnings.append(
            f"Requested amount INR {entered_amount:,.0f} exceeds auto-approve ceiling INR {auto_max_loan:,.0f} (requires higher-level review)."
        )

    policy_checks = [
        {
            "rule": "12-Digit Aadhaar Format",
            "policy_limit": "Exactly 12 digits",
            "actual_value": f"{len(_normalize_aadhaar(effective_aadhaar))} digits" if effective_aadhaar else "Missing",
            "passed": bool(effective_aadhaar) and validate_aadhaar_12_digits(effective_aadhaar)[0],
        },
        {
            "rule": "Exact Name Spelling Match",
            "policy_limit": "Identical across Aadhaar, PAN & all docs",
            "actual_value": "Matched" if not any("spelling" in m.lower() for m in mismatches) else "Mismatch detected",
            "passed": not any("spelling" in m.lower() for m in mismatches),
        },
        {
            "rule": "Required Documents",
            "policy_limit": ", ".join(required_docs),
            "actual_value": f"Detected {len(detected_documents)}/{len(required_docs)}" if not missing_docs else f"Missing: {', '.join(missing_docs)}",
            "passed": len(missing_docs) == 0,
        },
        {
            "rule": "Minimum Monthly Income",
            "policy_limit": f">= INR {min_income:,.0f}",
            "actual_value": f"INR {effective_income:,.0f}" if effective_income is not None else "Missing",
            "passed": effective_income is not None and effective_income >= min_income,
        },
        {
            "rule": "Debt-to-Income (DTI)",
            "policy_limit": f"<= {max_dti * 100:.0f}%",
            "actual_value": f"{dti_ratio * 100:.1f}%" if effective_income else "Pending",
            "passed": bool(effective_income) and dti_ratio <= max_dti,
        },
    ]

    valid_for_submission = (
        len(invalid_documents) == 0
        and len(mismatches) == 0
        and bool(effective_name)
        and bool(effective_pan)
        and bool(effective_aadhaar)
        and effective_income is not None
        and entered_amount is not None
        and entered_amount > 0
    )

    return {
        "extracted_fields": {
            "applicant_name": extracted_name,
            "pan_number": extracted_pan,
            "aadhaar_number": extracted_aadhaar,
            "monthly_income": extracted_income,
            "bank_branch": extracted_bank,
            "document_summary": "\n".join(ocr_texts),
        },
        "detected_documents": detected_documents,
        "per_document": per_document,
        "validation": {
            "valid_for_submission": valid_for_submission,
            "missing_information": missing_information,
            "mismatches": mismatches,
            "invalid_documents": invalid_documents,
            "policy_warnings": policy_warnings,
            "policy_checks": policy_checks,
            "proposed_emi": proposed_emi,
            "dti_percent": round(dti_ratio * 100.0, 2),
        },
    }
