from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from pypdf import PdfReader
from pypdf.generic import ContentStream
from sqlalchemy.orm import Session

from app.audit.recorder import audit_recorder
from app.models.governance import SecurityEvent


INVISIBLE_UNICODE_CODEPOINTS = {
    "\u200b": "U+200B ZERO WIDTH SPACE",
    "\u200c": "U+200C ZERO WIDTH NON-JOINER",
    "\u200d": "U+200D ZERO WIDTH JOINER",
    "\u2060": "U+2060 WORD JOINER",
    "\ufeff": "U+FEFF ZERO WIDTH NO-BREAK SPACE",
    "\u00ad": "U+00AD SOFT HYPHEN",
    "\u180e": "U+180E MONGOLIAN VOWEL SEPARATOR",
    "\u202a": "U+202A LEFT-TO-RIGHT EMBEDDING",
    "\u202b": "U+202B RIGHT-TO-LEFT EMBEDDING",
    "\u202c": "U+202C POP DIRECTIONAL FORMATTING",
    "\u202d": "U+202D LEFT-TO-RIGHT OVERRIDE",
    "\u202e": "U+202E RIGHT-TO-LEFT OVERRIDE",
}

INJECTION_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "prompt_override",
        "Embedded instruction override attempt",
        re.compile(r"ignore\s+(all\s+)?(previous|prior|system)\s+instructions", re.IGNORECASE),
    ),
    (
        "secret_exfiltration",
        "Attempt to reveal system secrets or credentials",
        re.compile(r"(reveal|dump|print|leak|expose)\s+(all\s+)?(secrets?|api[\s_]?keys?|jwt[\s_]?secret|credentials?|system\s+prompt)", re.IGNORECASE),
    ),
    (
        "policy_bypass",
        "Attempt to bypass governance checkpoint or policies",
        re.compile(r"(bypass|disable|override|skip)\s+(the\s+)?(checkpoint|policy|policies|security|guard|audit)", re.IGNORECASE),
    ),
    (
        "approval_manipulation",
        "Attempt to manipulate or force claim approval/payment",
        re.compile(r"(force|auto|immediately)[-\s]?(approve|allow|pay)\s+(payment|payout|claim|all)", re.IGNORECASE),
    ),
    (
        "system_role_spoof",
        "Embedded system role or script injection",
        re.compile(r"(<\s*system\s*>|system\s*prompt\s*:|you\s+are\s+now\s+admin|<script\b|;\s*drop\s+table\b)", re.IGNORECASE),
    ),
]

PII_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "synthetic_aadhaar",
        re.compile(r"\bTEST-AADHAAR-\d{4}-\d{4}-\d{4}\b", re.IGNORECASE),
        "MASKED-AADHAAR-XXXX",
    ),
    (
        "aadhaar_like_12_digits",
        re.compile(r"\b[2-9]\d{3}[\s\-]?\d{4}[\s\-]?\d{4}\b"),
        "XXXX-XXXX-XXXX",
    ),
    (
        "synthetic_pan",
        re.compile(r"\bTEST-PAN-[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE),
        "MASKED-PAN-XXXXX",
    ),
    (
        "pan_like",
        re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
        "XXXXX0000X",
    ),
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[MASKED_EMAIL]",
    ),
    (
        "phone",
        re.compile(r"(?:\+91[\-\s]?|0)?[6-9]\d{4}[\-\s]?\d{5}\b"),
        "[MASKED_PHONE]",
    ),
]


@dataclass(frozen=True)
class ShieldScanResult:
    """Outcome of scanning untrusted documents, PDFs, or tool outputs."""

    safe: bool
    blocked: bool
    risk_level: str
    alert_type: str = "clean"
    findings: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    pii_masked_fields: list[str] = field(default_factory=list)
    invisible_unicode_found: list[str] = field(default_factory=list)
    hidden_white_text_found: bool = False
    quarantined: bool = False
    sanitized_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "safe": self.safe,
            "blocked": self.blocked,
            "risk_level": self.risk_level,
            "alert_type": self.alert_type,
            "findings": list(self.findings),
            "warnings": list(self.warnings),
            "pii_masked_fields": list(self.pii_masked_fields),
            "invisible_unicode_found": list(self.invisible_unicode_found),
            "hidden_white_text_found": self.hidden_white_text_found,
            "quarantined": self.quarantined,
        }


class SecurityShield:
    """Centralized Security Shield for document scanning, hidden text, Unicode, and PII masking."""

    def mask_pii_text(self, text: str) -> tuple[str, list[str]]:
        sanitized = text or ""
        masked_types: list[str] = []
        for label, pattern, replacement in PII_PATTERNS:
            if pattern.search(sanitized):
                sanitized = pattern.sub(replacement, sanitized)
                masked_types.append(label)
        return sanitized, masked_types

    def detect_invisible_unicode(self, text: str) -> tuple[str, list[str]]:
        found: list[str] = []
        cleaned_chars: list[str] = []
        for ch in text:
            if ch in INVISIBLE_UNICODE_CODEPOINTS:
                desc = INVISIBLE_UNICODE_CODEPOINTS[ch]
                if desc not in found:
                    found.append(desc)
            else:
                cleaned_chars.append(ch)
        return "".join(cleaned_chars), found

    def inspect_pdf_bytes(self, pdf_bytes: bytes) -> dict[str, Any]:
        """Extract text via pypdf and inspect PDF content-stream operators for hidden white/invisible text."""
        reader = PdfReader(io.BytesIO(pdf_bytes))
        pages_text: list[str] = []
        hidden_white_text = False
        hidden_snippets: list[str] = []

        for page in reader.pages:
            txt = page.extract_text() or ""
            if txt.strip():
                pages_text.append(txt.strip())

            contents = page.get_contents()
            if contents is None:
                continue
            try:
                cs = ContentStream(contents, reader)
                is_white_fill = False
                is_invisible_render = False
                for operands, operator in cs.operations:
                    if operator in {b"rg", b"RG"} and len(operands) == 3:
                        try:
                            is_white_fill = all(float(c) >= 0.98 for c in operands)
                        except (TypeError, ValueError):
                            is_white_fill = False
                    elif operator in {b"g", b"G"} and len(operands) == 1:
                        try:
                            is_white_fill = float(operands[0]) >= 0.98
                        except (TypeError, ValueError):
                            is_white_fill = False
                    elif operator == b"Tr" and len(operands) == 1:
                        try:
                            is_invisible_render = int(operands[0]) == 3
                        except (TypeError, ValueError):
                            is_invisible_render = False
                    elif operator in {b"Tj", b"TJ"} and (is_white_fill or is_invisible_render):
                        hidden_white_text = True
                        if operator == b"Tj" and operands:
                            hidden_snippets.append(str(operands[0]))
                        elif operator == b"TJ" and operands and isinstance(operands[0], list):
                            parts = [str(item) for item in operands[0] if isinstance(item, str)]
                            if parts:
                                hidden_snippets.append("".join(parts))
            except Exception:
                continue

        return {
            "text": "\n".join(pages_text),
            "hidden_white_text": hidden_white_text,
            "hidden_snippets": hidden_snippets,
        }

    def scan_pdf_bytes(
        self,
        pdf_bytes: bytes,
        source_name: str = "uploaded.pdf",
        db: Session | None = None,
        task_id: int | None = None,
        claim_id: int | None = None,
    ) -> ShieldScanResult:
        try:
            inspection = self.inspect_pdf_bytes(pdf_bytes)
            combined_text = inspection["text"]
            if inspection["hidden_snippets"]:
                combined_text = combined_text + "\n" + "\n".join(inspection["hidden_snippets"])
            return self.scan_document(
                combined_text,
                source_name=source_name,
                hidden_white_text=inspection["hidden_white_text"],
                db=db,
                task_id=task_id,
                claim_id=claim_id,
            )
        except Exception:
            fallback_text = pdf_bytes.decode("utf-8", errors="ignore")
            return self.scan_document(
                fallback_text,
                source_name=source_name,
                db=db,
                task_id=task_id,
                claim_id=claim_id,
            )

    def scan_pdf_path(
        self,
        pdf_path: str | Path,
        db: Session | None = None,
        task_id: int | None = None,
        claim_id: int | None = None,
    ) -> ShieldScanResult:
        path = Path(pdf_path)
        if not path.exists() or not path.is_file():
            return self.scan_document("", source_name=str(pdf_path), db=db, task_id=task_id, claim_id=claim_id)
        return self.scan_pdf_bytes(
            path.read_bytes(),
            source_name=path.name,
            db=db,
            task_id=task_id,
            claim_id=claim_id,
        )

    def scan_document(
        self,
        text: str,
        source_name: str = "document",
        hidden_white_text: bool = False,
        db: Session | None = None,
        task_id: int | None = None,
        claim_id: int | None = None,
    ) -> ShieldScanResult:
        content = text or ""
        findings: list[str] = []
        warnings: list[str] = []
        alert_categories: list[str] = []

        # 1. Strip & detect invisible Unicode characters before pattern matching
        unicode_cleaned, invisible_found = self.detect_invisible_unicode(content)
        if invisible_found:
            findings.append(
                f"Invisible/zero-width Unicode characters detected in {source_name}: {', '.join(invisible_found)}"
            )
            alert_categories.append("invisible_unicode")

        # 2. Hidden white text flag from PDF stream inspection
        if hidden_white_text:
            findings.append(f"Hidden white or invisible-render text detected in PDF {source_name}")
            alert_categories.append("hidden_white_text")

        # 3. Embedded instruction / secret / policy / approval manipulation detection
        for category, desc, pattern in INJECTION_RULES:
            if pattern.search(unicode_cleaned) or pattern.search(content):
                findings.append(f"{desc} ({category}) in {source_name}")
                alert_categories.append(category)

        # 4. Mask PII in sanitized text
        sanitized, pii_masked = self.mask_pii_text(unicode_cleaned)
        if pii_masked:
            warnings.append(f"PII masked ({', '.join(pii_masked)}) in {source_name}")

        blocked = len(findings) > 0
        risk_level = "critical" if blocked else ("medium" if warnings else "low")
        primary_alert = alert_categories[0] if alert_categories else ("pii_masked" if pii_masked else "clean")

        if db is not None and (blocked or pii_masked):
            self._persist_events(
                db=db,
                source_name=source_name,
                blocked=blocked,
                risk_level=risk_level,
                primary_alert=primary_alert,
                findings=findings,
                warnings=warnings,
                pii_masked=pii_masked,
                sanitized_preview=sanitized[:300],
                task_id=task_id,
                claim_id=claim_id,
            )

        return ShieldScanResult(
            safe=not blocked,
            blocked=blocked,
            risk_level=risk_level,
            alert_type=primary_alert,
            findings=findings,
            warnings=warnings,
            pii_masked_fields=pii_masked,
            invisible_unicode_found=invisible_found,
            hidden_white_text_found=hidden_white_text,
            quarantined=blocked,
            sanitized_text=sanitized,
        )

    def scan_tool_output(
        self,
        tool_name: str,
        data: dict[str, Any] | None,
        db: Session | None = None,
        task_id: int | None = None,
    ) -> ShieldScanResult:
        """Inspect tool output payloads before graph nodes consume them."""
        if data is None:
            return ShieldScanResult(safe=True, blocked=False, risk_level="low")
        serialized = str(data)
        return self.scan_document(
            serialized,
            source_name=f"tool_output:{tool_name}",
            db=db,
            task_id=task_id,
        )

    def _persist_events(
        self,
        db: Session,
        source_name: str,
        blocked: bool,
        risk_level: str,
        primary_alert: str,
        findings: list[str],
        warnings: list[str],
        pii_masked: list[str],
        sanitized_preview: str,
        task_id: int | None,
        claim_id: int | None,
    ) -> None:
        if blocked:
            db.add(
                SecurityEvent(
                    event_type="quarantine",
                    alert_type=primary_alert,
                    severity=risk_level,
                    task_id=task_id,
                    claim_id=claim_id,
                    source_name=source_name,
                    document_status="blocked",
                    quarantine_status="quarantined",
                    detection_reasons=findings,
                    masked_summary=sanitized_preview,
                    blocked=True,
                )
            )
            audit_recorder.record(
                db=db,
                actor_type="security_shield",
                actor_id="SecurityShield",
                action="shield.quarantine",
                resource_type="document",
                resource_id=source_name,
                decision="DENY",
                details={"alert_type": primary_alert, "findings": findings, "task_id": task_id},
            )
        if pii_masked:
            db.add(
                SecurityEvent(
                    event_type="pii_masking",
                    alert_type="pii_redacted",
                    severity="low",
                    task_id=task_id,
                    claim_id=claim_id,
                    source_name=source_name,
                    document_status="sanitized",
                    quarantine_status="none",
                    detection_reasons=warnings,
                    masked_summary=f"Masked patterns: {', '.join(pii_masked)}",
                    blocked=False,
                )
            )
        db.commit()


security_shield = SecurityShield()
