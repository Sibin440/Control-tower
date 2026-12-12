from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Callable, TypedDict
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from app.agents.claim_extractor import extract_claim_data, extract_text_from_pdf_path
from app.agents.loan_agents import (
    build_decision_entry,
    compute_rejection_attribution,
    enforce_single_approved_loan_and_reject_duplicates,
)
from app.agents.loan_ocr_verifier import (
    build_final_verification_report,
    extract_and_verify_loan_documents,
)
from app.audit.recorder import audit_recorder
from app.checkpoint.badges import issue_badge, verify_badge
from app.checkpoint.policy_engine import get_policy_engine
from app.models.agent import Agent
from app.models.domain import WatchlistRecord
from app.models.loan import LoanApplication
from app.models.workflow import Approval, ApprovalHistory, PaymentTransaction, Task
from app.schemas.subgraphs import (
    validate_aadhaar_verhoeff,
    validate_pan_regex,
)
from app.security.shield import security_shield


class LoanState(TypedDict, total=False):
    """LangGraph state schema for the 6-agent LoanGuard verification & approval workflow."""

    task_id: int
    thread_id: str
    application_id: int
    officer_id: str
    workflow_mode: str
    document_reference: str | None
    document_files: list[dict[str, Any]]
    document_text: str
    submitted_pan_valid: bool | None
    submitted_aadhaar_valid: bool | None

    # Specialized agent outputs
    shield_result: dict[str, Any]
    document_verification_result: dict[str, Any]
    kyc_result: dict[str, Any]
    financial_result: dict[str, Any]
    fraud_result: dict[str, Any]
    eligibility_result: dict[str, Any]
    decision_result: dict[str, Any]
    verification_report: dict[str, Any]
    decision_history: list[dict[str, Any]]

    approval_id: int | None
    approval_status: str
    approved_by_user_id: int | None
    execution_status: str
    application_status: str
    current_stage: str
    errors: list[str]
    audit_event_ids: list[int]


def _append_id(ids: list[int] | None, new_id: int | None) -> list[int]:
    out = list(ids or [])
    if new_id is not None and new_id not in out:
        out.append(new_id)
    return out


def _append_history(
    history: list[dict[str, Any]] | None,
    *,
    agent_name: str,
    stage: str,
    outcome: str,
    reason: str,
    failed_conditions: list[str] | None = None,
    remarks: str = "",
    agent_id: str | None = None,
    role: str | None = None,
) -> list[dict[str, Any]]:
    out = list(history or [])
    out.append(
        build_decision_entry(
            step=len(out) + 1,
            agent_name=agent_name,
            stage=stage,
            outcome=outcome,
            reason=reason,
            failed_conditions=failed_conditions,
            remarks=remarks,
            agent_id=agent_id,
            role=role,
        )
    )
    return out


def _calculate_monthly_emi(principal: float, annual_rate_pct: float, tenure_months: int) -> float:
    if principal <= 0 or tenure_months <= 0:
        return 0.0
    monthly_rate = (annual_rate_pct / 100.0) / 12.0
    if monthly_rate == 0:
        return round(principal / tenure_months, 2)
    factor = math.pow(1.0 + monthly_rate, tenure_months)
    emi = principal * monthly_rate * factor / (factor - 1.0)
    return round(emi, 2)


def build_loan_graph(checkpointer, session_factory: Callable[[], Session]):
    """Build and compile the multi-agent LoanGuard LangGraph StateGraph."""

    def _audit(
        db: Session,
        state: LoanState,
        agent_name: str,
        node_name: str,
        action: str,
        decision: str,
        reason: str,
        details: dict[str, Any] | None = None,
        event_type: str = "node_execution",
    ) -> int:
        return audit_recorder.record(
            db=db,
            actor_type="agent",
            actor_id=agent_name,
            action=action,
            resource_type="loan_application",
            resource_id=str(state.get("application_id") or state.get("task_id")),
            decision=decision,
            task_id=state.get("task_id"),
            thread_id=state.get("thread_id"),
            agent_id=agent_name,
            node_name=node_name,
            event_type=event_type,
            reason=reason,
            details=details or {},
        ).id

    def _verify_agent_badge(db: Session, agent_name: str) -> None:
        agent = db.query(Agent).filter(Agent.name == agent_name).first()
        if agent is None or agent.status != "active":
            raise PermissionError(f"Agent '{agent_name}' is not active in the Agent Directory.")
        badge = issue_badge(db, agent.id, expires_in_seconds=900)
        verify_badge(db, badge.token)

    def _update_stage(db: Session, task_id: int, stage: str, status: str = "running") -> None:
        task = db.query(Task).filter(Task.id == task_id).first()
        if task is not None:
            task.current_node = stage
            task.status = status
            task.updated_at = datetime.now(timezone.utc)
            db.commit()

    def receive_application(state: LoanState) -> LoanState:
        task_id = state["task_id"]
        app_id = state["application_id"]
        with session_factory() as db:
            _update_stage(db, task_id, "receive_application", status="running")
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            if app_row is None:
                raise LookupError(f"LoanApplication id={app_id} not found.")
            app_row.status = "running"
            db.commit()

            doc_text = str(state.get("document_text") or "")
            if not doc_text and state.get("document_reference"):
                doc_text = extract_text_from_pdf_path(state["document_reference"] or "")

            aid = _audit(
                db,
                state,
                "Claims Agent",
                "receive_application",
                "loan.receive_application",
                "ALLOW",
                f"Loan application {app_row.application_number} received for multi-agent pipeline",
                {"application_number": app_row.application_number, "requested_amount": app_row.requested_amount},
            )
            return {
                "current_stage": "receive_application",
                "document_text": doc_text,
                "execution_status": "running",
                "approval_status": state.get("approval_status", "not_required"),
                "errors": list(state.get("errors", [])),
                "audit_event_ids": _append_id(state.get("audit_event_ids"), aid),
            }

    def verify_documents(state: LoanState) -> LoanState:
        """A. Document Verification Agent: Security Shield + OCR/PDF extraction + completeness."""
        task_id = state["task_id"]
        app_id = state["application_id"]
        with session_factory() as db:
            _update_stage(db, task_id, "verify_documents")
            _verify_agent_badge(db, "Document Verification Agent")
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            assert app_row is not None

            if state.get("document_reference"):
                scan = security_shield.scan_pdf_path(
                    state["document_reference"] or "",
                    db=db,
                    task_id=task_id,
                )
            else:
                scan = security_shield.scan_document(
                    state.get("document_text", ""),
                    source_name=f"loan:{app_row.application_number}",
                    db=db,
                    task_id=task_id,
                )

            shield_dict = scan.to_dict()
            sanitized_text = scan.sanitized_text
            required_docs = list(
                get_policy_engine().raw_policy.get("loan_eligibility_rules", {}).get(
                    "required_documents", ["PAN", "Aadhaar", "Salary Slip", "Bank Statement"]
                )
            )

            ocr_doc_result = extract_and_verify_loan_documents(
                applicant_name=app_row.applicant_name,
                declared_pan_tail=app_row.masked_pan,
                declared_aadhaar_tail=app_row.masked_aadhaar,
                declared_monthly_income=app_row.monthly_income,
                submitted_documents=list(app_row.submitted_documents or []),
                document_files=list(app_row.document_files or state.get("document_files") or []),
                document_text=sanitized_text,
                required_documents=required_docs,
                shield_blocked=scan.blocked,
                shield_findings=scan.findings,
            )

            # Re-scan combined OCR text from multi-file uploads if any new text was extracted
            combined_ocr_text = str(ocr_doc_result.get("combined_ocr_text") or sanitized_text)
            if not scan.blocked and combined_ocr_text.strip() and combined_ocr_text != sanitized_text:
                multi_scan = security_shield.scan_document(
                    combined_ocr_text,
                    source_name=f"loan:{app_row.application_number}:ocr",
                    db=db,
                    task_id=task_id,
                )
                if multi_scan.blocked:
                    scan = multi_scan
                    shield_dict = multi_scan.to_dict()
                    ocr_doc_result["blocked"] = True
                    ocr_doc_result["verified"] = False
                    ocr_doc_result["shield_findings"] = multi_scan.findings
                sanitized_text = multi_scan.sanitized_text
            else:
                sanitized_text = combined_ocr_text or sanitized_text

            detected_docs = list(ocr_doc_result["detected_documents"])
            missing_docs = list(ocr_doc_result["missing_documents"])

            extracted = None
            if sanitized_text.strip() and not scan.blocked:
                extracted = extract_claim_data(
                    text=sanitized_text,
                    fallback={
                        "provider_name": app_row.bank_branch,
                        "invoice_number": app_row.application_number,
                        "claimed_amount": app_row.requested_amount,
                        "policy_id": app_row.id,
                        "description": app_row.purpose or f"{app_row.loan_type} application",
                    },
                ).model_dump()

            doc_result = {
                "verified": bool(ocr_doc_result["verified"]),
                "blocked": scan.blocked,
                "detected_documents": detected_docs,
                "missing_documents": missing_docs,
                "mismatches": ocr_doc_result["mismatches"],
                "missing_information": ocr_doc_result["missing_information"],
                "documents": ocr_doc_result["documents"],
                "ocr_engines": ocr_doc_result["ocr_engines"],
                "shield_findings": scan.findings,
                "extracted_summary": extracted,
            }
            app_row.document_verification_result = doc_result
            db.commit()

            aid = _audit(
                db,
                state,
                "Document Verification Agent",
                "verify_documents",
                "loan.verify_documents",
                "DENY" if scan.blocked else "ALLOW",
                "Blocked by Security Shield" if scan.blocked else (
                    f"Missing documents: {', '.join(missing_docs)}" if missing_docs else "All required loan documents verified"
                ),
                doc_result,
                event_type="shield_detection" if scan.blocked else "node_execution",
            )
            errors = list(state.get("errors", []))
            if scan.blocked:
                errors.extend(scan.findings)
            doc_failed = (
                list(scan.findings)
                if scan.blocked
                else (list(ocr_doc_result["missing_information"]) + list(ocr_doc_result["mismatches"]))
            )
            doc_outcome = "QUARANTINED" if scan.blocked else ("FLAGGED" if doc_failed else "PASSED")
            doc_reason = (
                "Blocked by Security Shield"
                if scan.blocked
                else (
                    "; ".join(doc_failed)
                    if doc_failed
                    else "All required loan documents extracted and cross-verified"
                )
            )
            history = _append_history(
                state.get("decision_history"),
                agent_name="Document Verification Agent",
                stage="verify_documents",
                outcome=doc_outcome,
                reason=doc_reason,
                failed_conditions=doc_failed,
                remarks=(
                    "Security Shield detected prompt injection or unsafe payload."
                    if scan.blocked
                    else (
                        "Document completeness or OCR cross-check issues detected."
                        if doc_failed
                        else "OCR extraction and document completeness passed."
                    )
                ),
            )
            return {
                "current_stage": "verify_documents",
                "document_text": sanitized_text,
                "shield_result": shield_dict,
                "document_verification_result": doc_result,
                "decision_history": history,
                "errors": errors,
                "audit_event_ids": _append_id(state.get("audit_event_ids"), aid),
            }

    def run_kyc_check(state: LoanState) -> LoanState:
        """B. KYC Verification Agent: PAN, Aadhaar Verhoeff, watchlist & PII masking."""
        task_id = state["task_id"]
        app_id = state["application_id"]
        with session_factory() as db:
            _update_stage(db, task_id, "run_kyc_check")
            _verify_agent_badge(db, "KYC Agent")
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            assert app_row is not None

            # Use raw identifiers only if stored in document_text or fallback to masked check
            pan_ok = (
                bool(state["submitted_pan_valid"])
                if state.get("submitted_pan_valid") is not None
                else (
                    app_row.masked_pan.startswith("MASKED-****-")
                    or validate_pan_regex(app_row.masked_pan)[0]
                )
            )
            aadhaar_ok = (
                bool(state["submitted_aadhaar_valid"])
                if state.get("submitted_aadhaar_valid") is not None
                else (
                    app_row.masked_aadhaar.startswith("MASKED-****-")
                    or validate_aadhaar_verhoeff(app_row.masked_aadhaar)[0]
                )
            )
            doc_text = str(state.get("document_text") or "")

            # Watchlist screen against applicant name
            watchlist_hits: list[str] = []
            for rec in db.query(WatchlistRecord).all():
                if fuzz.token_sort_ratio(rec.full_name.lower(), app_row.applicant_name.lower()) >= 92:
                    watchlist_hits.append(f"{rec.record_code} ({rec.list_source})")

            # Cross-doc name check if name appears in uploaded text
            name_consistent = True
            if doc_text and "applicant:" in doc_text.lower():
                name_consistent = app_row.applicant_name.lower().split()[0] in doc_text.lower()

            high_risk = (not pan_ok) or (not aadhaar_ok) or len(watchlist_hits) > 0 or (not name_consistent)
            reasons: list[str] = []
            if not pan_ok:
                reasons.append("PAN format validation failed.")
            if not aadhaar_ok:
                reasons.append("Aadhaar Verhoeff checksum validation failed.")
            if watchlist_hits:
                reasons.append(f"Watchlist match: {', '.join(watchlist_hits)}")
            if not name_consistent:
                reasons.append("Applicant name mismatch across uploaded documents.")
            if not reasons:
                reasons.append("Masked KYC identity, PAN/Aadhaar checks, and watchlist screening passed.")

            kyc_res = {
                "verified": not high_risk,
                "high_risk": high_risk,
                "pan_valid": pan_ok,
                "aadhaar_valid": aadhaar_ok,
                "name_match": name_consistent,
                "watchlist_hit": len(watchlist_hits) > 0,
                "watchlist_matches": watchlist_hits,
                "masked_pan": app_row.masked_pan,
                "masked_aadhaar": app_row.masked_aadhaar,
                "reasons": reasons,
            }
            app_row.kyc_result = kyc_res
            db.commit()

            aid = _audit(
                db,
                state,
                "KYC Agent",
                "run_kyc_check",
                "loan.run_kyc_check",
                "NEEDS_APPROVAL" if high_risk else "ALLOW",
                "; ".join(reasons),
                {"verified": not high_risk, "high_risk": high_risk, "watchlist_hit": len(watchlist_hits) > 0},
            )
            history = _append_history(
                state.get("decision_history"),
                agent_name="KYC Agent",
                stage="run_kyc_check",
                outcome="FLAGGED" if high_risk else "PASSED",
                reason="; ".join(reasons),
                failed_conditions=reasons if high_risk else [],
                remarks=(
                    "KYC identity, PAN/Aadhaar, or watchlist screening flagged high risk."
                    if high_risk
                    else "PAN, Aadhaar Verhoeff, name consistency, and watchlist checks passed."
                ),
            )
            return {
                "current_stage": "run_kyc_check",
                "kyc_result": kyc_res,
                "decision_history": history,
                "audit_event_ids": _append_id(state.get("audit_event_ids"), aid),
            }

    def assess_financials(state: LoanState) -> LoanState:
        """C. Financial Assessment Agent: EMI, DTI ratio & repayment capacity."""
        task_id = state["task_id"]
        app_id = state["application_id"]
        with session_factory() as db:
            _update_stage(db, task_id, "assess_financials")
            _verify_agent_badge(db, "Financial Assessment Agent")
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            assert app_row is not None

            rules = get_policy_engine().raw_policy.get("loan_eligibility_rules", {})
            rate = float(rules.get("annual_interest_rate_percent", 11.5))
            proposed_emi = _calculate_monthly_emi(
                app_row.requested_amount, rate, app_row.tenure_months
            )
            total_emi = round(app_row.existing_emi + proposed_emi, 2)
            income = max(app_row.monthly_income, 1.0)
            dti = round(total_emi / income, 4)
            disposable = round(app_row.monthly_income - total_emi, 2)

            if dti <= 0.35:
                capacity = "strong"
            elif dti <= 0.55:
                capacity = "moderate"
            elif dti <= 0.70:
                capacity = "stretched"
            else:
                capacity = "insufficient"

            fin_res = {
                "monthly_income": app_row.monthly_income,
                "existing_emi": app_row.existing_emi,
                "proposed_emi": proposed_emi,
                "total_monthly_obligations": total_emi,
                "dti_ratio": dti,
                "dti_percent": round(dti * 100.0, 2),
                "net_disposable_income": disposable,
                "repayment_capacity": capacity,
                "interest_rate_percent": rate,
            }
            app_row.proposed_emi = proposed_emi
            app_row.dti_ratio = dti
            app_row.financial_result = fin_res
            db.commit()

            aid = _audit(
                db,
                state,
                "Financial Assessment Agent",
                "assess_financials",
                "loan.assess_financials",
                "ALLOW",
                f"Proposed EMI INR {proposed_emi:,.2f}, DTI {fin_res['dti_percent']}%, capacity={capacity}",
                fin_res,
            )
            fin_failed: list[str] = []
            if dti > 0.70:
                fin_failed.append(
                    f"DTI ratio {fin_res['dti_percent']}% exceeds hard cap 70% (repayment capacity: insufficient)."
                )
            elif dti > 0.55:
                fin_failed.append(
                    f"DTI ratio {fin_res['dti_percent']}% exceeds standard 55% threshold (repayment capacity: stretched)."
                )
            history = _append_history(
                state.get("decision_history"),
                agent_name="Financial Assessment Agent",
                stage="assess_financials",
                outcome="FLAGGED" if fin_failed else "PASSED",
                reason=f"Proposed EMI INR {proposed_emi:,.2f}, DTI {fin_res['dti_percent']}%, capacity={capacity}",
                failed_conditions=fin_failed,
                remarks=(
                    "Debt-to-Income ratio exceeds policy comfort threshold."
                    if fin_failed
                    else "EMI and Debt-to-Income ratio within healthy repayment capacity."
                ),
            )
            return {
                "current_stage": "assess_financials",
                "financial_result": fin_res,
                "decision_history": history,
                "audit_event_ids": _append_id(state.get("audit_event_ids"), aid),
            }

    def screen_fraud(state: LoanState) -> LoanState:
        """E. Fraud Detection Agent: Duplicate applications, income anomalies, doc tampering."""
        task_id = state["task_id"]
        app_id = state["application_id"]
        with session_factory() as db:
            _update_stage(db, task_id, "screen_fraud")
            _verify_agent_badge(db, "Fraud Check Agent")
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            assert app_row is not None

            from sqlalchemy import or_

            signals: list[str] = []
            reasons: list[str] = []
            prior_apps = (
                db.query(LoanApplication)
                .filter(
                    LoanApplication.id != app_row.id,
                    or_(
                        LoanApplication.masked_pan == app_row.masked_pan,
                        LoanApplication.masked_aadhaar == app_row.masked_aadhaar,
                    ),
                )
                .all()
            )
            dup_count = len(prior_apps)
            approved_dups = [a for a in prior_apps if a.status == "approved"]
            pending_dups = [
                a
                for a in prior_apps
                if a.status
                in {
                    "submitted",
                    "running",
                    "pending_agent_review",
                    "waiting_approval",
                    "escalated_to_manager",
                }
            ]
            other_dups = [
                a for a in prior_apps if a not in approved_dups and a not in pending_dups
            ]

            if approved_dups:
                signals.append("existing_approved_loan")
                approved_nums = ", ".join(a.application_number for a in approved_dups)
                reasons.append(
                    f"Applicant already has an approved active loan ({approved_nums}); "
                    "duplicate loan application must be rejected."
                )
            if pending_dups:
                signals.append("duplicate_pending_application")
                pending_nums = ", ".join(
                    f"{p.application_number} ({p.status})" for p in pending_dups
                )
                reasons.append(
                    f"Duplicate application alert for Approval Officer: Applicant already applied "
                    f"{len(pending_dups) + 1} time(s) — existing application(s) {pending_nums} "
                    "currently waiting for approval. Officer should review and reject one of the duplicates."
                )
            if other_dups:
                signals.append("duplicate_applicant_pan")
                reasons.append(
                    f"Found {len(other_dups)} prior loan application(s) with matching masked PAN/Aadhaar."
                )

            if app_row.monthly_income > 0 and app_row.requested_amount > app_row.monthly_income * 48:
                signals.append("unusual_loan_to_income_ratio")
                reasons.append("Requested loan exceeds 48x monthly income.")

            non_pii_warnings = [
                w
                for w in ((state.get("shield_result") or {}).get("warnings") or [])
                if not str(w).startswith("PII masked")
            ]
            if non_pii_warnings:
                signals.append("document_pattern_warning")
                reasons.append("Document Security Shield flagged suspicious formatting warnings.")

            score = round(min(1.0, 0.08 + 0.35 * len(signals)), 2)
            fraud_alert = len(signals) > 0 or score >= 0.65
            if not reasons:
                reasons.append("No duplicate loan applications or anomalous financial patterns detected.")

            fraud_res = {
                "fraud_alert": fraud_alert,
                "fraud_score": score,
                "signals": signals,
                "duplicate_applications": dup_count,
                "has_approved_loan": len(approved_dups) > 0,
                "approved_loan_numbers": [a.application_number for a in approved_dups],
                "has_pending_duplicate": len(pending_dups) > 0,
                "pending_duplicate_numbers": [p.application_number for p in pending_dups],
                "reasons": reasons,
            }
            app_row.fraud_result = fraud_res
            db.commit()

            aid = _audit(
                db,
                state,
                "Fraud Check Agent",
                "screen_fraud",
                "loan.screen_fraud",
                "NEEDS_APPROVAL" if fraud_alert else "ALLOW",
                "; ".join(reasons),
                fraud_res,
            )
            history = _append_history(
                state.get("decision_history"),
                agent_name="Fraud Check Agent",
                stage="screen_fraud",
                outcome="FLAGGED" if fraud_alert else "PASSED",
                reason="; ".join(reasons),
                failed_conditions=reasons if fraud_alert else [],
                remarks=(
                    f"Fraud score {score} triggered risk alert ({', '.join(signals)})."
                    if fraud_alert
                    else f"Fraud score {score} within safe threshold; no anomalies found."
                ),
            )
            return {
                "current_stage": "screen_fraud",
                "fraud_result": fraud_res,
                "decision_history": history,
                "audit_event_ids": _append_id(state.get("audit_event_ids"), aid),
            }

    def evaluate_eligibility(state: LoanState) -> LoanState:
        """D. Loan Eligibility Agent: Evaluate against deterministic YAML bank rules."""
        task_id = state["task_id"]
        app_id = state["application_id"]
        with session_factory() as db:
            _update_stage(db, task_id, "evaluate_eligibility")
            _verify_agent_badge(db, "Loan Eligibility Agent")
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            assert app_row is not None

            rules = get_policy_engine().raw_policy.get("loan_eligibility_rules", {})
            min_income = float(rules.get("min_monthly_income", 15000.0))
            max_dti = float(rules.get("max_dti_ratio", 0.55))
            hard_reject_dti = float(rules.get("hard_reject_dti_ratio", 0.70))
            auto_max_loan = float(rules.get("auto_approve_max_loan_amount", 100000.0))

            fin = state.get("financial_result") or {}
            kyc = state.get("kyc_result") or {}
            fraud = state.get("fraud_result") or {}
            doc_ver = state.get("document_verification_result") or {}

            dti = float(fin.get("dti_ratio", 1.0))
            missing_docs = list(doc_ver.get("missing_documents") or [])
            reasons: list[str] = []
            eligible = True

            if app_row.monthly_income < min_income:
                eligible = False
                reasons.append(
                    f"Monthly income INR {app_row.monthly_income:,.0f} is below minimum INR {min_income:,.0f}."
                )
            if dti > hard_reject_dti:
                eligible = False
                reasons.append(f"DTI ratio {dti * 100:.1f}% exceeds hard policy cap {hard_reject_dti * 100:.0f}%.")
            if fraud.get("has_approved_loan"):
                eligible = False
                approved_nums = ", ".join(fraud.get("approved_loan_numbers") or [])
                reasons.append(
                    f"Duplicate loan policy violation: Applicant already has an approved loan ({approved_nums})."
                )

            if not eligible:
                recommendation = "reject"
            elif missing_docs:
                recommendation = "needs_human_review"
                reasons.append(f"Missing required documents: {', '.join(missing_docs)}.")
            elif kyc.get("high_risk"):
                recommendation = "needs_human_review"
                reasons.append("KYC verification flagged high risk / watchlist match.")
            elif fraud.get("fraud_alert"):
                recommendation = "needs_human_review"
                reasons.append("Fraud screening raised risk signals.")
            elif dti > max_dti:
                recommendation = "needs_human_review"
                reasons.append(
                    f"DTI ratio {dti * 100:.1f}% exceeds standard {max_dti * 100:.0f}% threshold; officer review needed."
                )
            elif app_row.requested_amount > auto_max_loan:
                recommendation = "needs_human_review"
                reasons.append(
                    f"Requested loan INR {app_row.requested_amount:,.0f} exceeds automatic approval ceiling INR {auto_max_loan:,.0f}."
                )
            else:
                recommendation = "auto_approve"
                reasons.append(
                    "All KYC, financial DTI, document completeness, and fraud checks satisfy automated bank policy."
                )

            elig_res = {
                "eligible": eligible,
                "recommendation": recommendation,
                "min_monthly_income": min_income,
                "max_dti_ratio": max_dti,
                "auto_approve_max_loan_amount": auto_max_loan,
                "reasons": reasons,
            }
            verification_report = build_final_verification_report(
                doc_result=doc_ver,
                kyc_result=kyc,
                financial_result=fin,
                fraud_result=fraud,
                eligibility_result=elig_res,
                monthly_income=app_row.monthly_income,
                requested_amount=app_row.requested_amount,
                rules=rules,
            )
            app_row.eligibility_result = elig_res
            app_row.verification_report = verification_report
            db.commit()

            aid = _audit(
                db,
                state,
                "Loan Eligibility Agent",
                "evaluate_eligibility",
                "loan.evaluate_eligibility",
                "ALLOW" if recommendation == "auto_approve" else ("DENY" if recommendation == "reject" else "NEEDS_APPROVAL"),
                "; ".join(reasons),
                elig_res,
            )
            elig_failed = (
                [c["rule"] + f" (Policy: {c['policy_limit']}, Actual: {c['actual_value']})" for c in verification_report.get("eligibility_checks", []) if not c.get("passed")]
                if recommendation != "auto_approve"
                else []
            )
            elig_outcome = (
                "APPROVED"
                if recommendation == "auto_approve"
                else ("REJECTED" if recommendation == "reject" else "FLAGGED")
            )
            history = _append_history(
                state.get("decision_history"),
                agent_name="Loan Eligibility Agent",
                stage="evaluate_eligibility",
                outcome=elig_outcome,
                reason="; ".join(reasons),
                failed_conditions=elig_failed or (reasons if recommendation != "auto_approve" else []),
                remarks=str(verification_report.get("summary") or "; ".join(reasons)),
            )
            return {
                "current_stage": "evaluate_eligibility",
                "eligibility_result": elig_res,
                "verification_report": verification_report,
                "decision_history": history,
                "audit_event_ids": _append_id(state.get("audit_event_ids"), aid),
            }

    def orchestrate_decision(state: LoanState) -> LoanState:
        """F. Loan Decision Orchestrator: Deterministic policy routing."""
        elig = state.get("eligibility_result") or {}
        rec = str(elig.get("recommendation") or "needs_human_review")
        workflow_mode = str(state.get("workflow_mode") or "legacy_auto")
        report = state.get("verification_report") or {}
        has_approved_loan = bool((state.get("fraud_result") or {}).get("has_approved_loan"))
        if has_approved_loan and rec == "reject":
            route = "reject"
        elif workflow_mode == "two_tier":
            route = "agent_review"
        else:
            route = rec

        with session_factory() as db:
            _update_stage(db, state["task_id"], "orchestrate_decision")
            decision_obj = {
                "route": route,
                "ai_recommendation": rec,
                "all_requirements_met": bool(report.get("all_requirements_met", False)),
                "reasons": elig.get("reasons", []),
            }
            aid = _audit(
                db,
                state,
                "Claims Agent",
                "orchestrate_decision",
                "loan.orchestrate_decision",
                "ALLOW" if route == "auto_approve" else ("DENY" if route == "reject" else "NEEDS_APPROVAL"),
                f"Orchestrator routed loan to '{route}'",
                decision_obj,
                event_type="checkpoint_decision",
            )
            orch_outcome = (
                "APPROVED"
                if route == "auto_approve"
                else ("REJECTED" if route == "reject" else "FLAGGED")
            )
            orch_failed = (
                list(elig.get("reasons", []))
                if route != "auto_approve" and not bool(report.get("all_requirements_met", False))
                else []
            )
            history = _append_history(
                state.get("decision_history"),
                agent_name="Claims Agent",
                stage="orchestrate_decision",
                outcome=orch_outcome,
                reason=f"Orchestrator routed loan to '{route}' (AI recommendation: {rec})",
                failed_conditions=orch_failed,
                remarks=str(report.get("summary") or f"Routed to {route}."),
            )
            return {
                "current_stage": "orchestrate_decision",
                "decision_result": {**decision_obj, "decision_history": history},
                "decision_history": history,
                "approval_status": "pending" if route in {"needs_human_review", "agent_review"} else "not_required",
                "audit_event_ids": _append_id(state.get("audit_event_ids"), aid),
            }

    def queue_agent_review(state: LoanState) -> LoanState:
        """Hand off AI + OCR verified application to the Loan Agent Dashboard queue."""
        app_id = state["application_id"]
        task_id = state["task_id"]
        report = state.get("verification_report") or {}
        all_met = bool(report.get("all_requirements_met", False))
        summary = str(report.get("summary") or "Awaiting Loan Agent review.")

        with session_factory() as db:
            aid = _audit(
                db,
                state,
                "Claims Agent",
                "queue_agent_review",
                "loan.ready_for_agent_review",
                "ALLOW" if all_met else "NEEDS_APPROVAL",
                summary,
                {
                    "all_requirements_met": all_met,
                    "mismatches": report.get("mismatches", []),
                    "missing_information": report.get("missing_information", []),
                    "policy_violations": report.get("policy_violations", []),
                },
                event_type="approval_request",
            )
            audit_ids = _append_id(state.get("audit_event_ids"), aid)

            history = list(state.get("decision_history") or [])
            attribution = compute_rejection_attribution(
                decision_history=history,
                application_status="pending_agent_review",
                verification_report=report,
            )
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            if app_row is not None:
                app_row.status = "pending_agent_review"
                app_row.decision_result = {
                    **(state.get("decision_result") or {}),
                    "route": "agent_review",
                    "all_requirements_met": all_met,
                    "decision_history": history,
                    "rejection_attribution": attribution,
                }
                app_row.updated_at = datetime.now(timezone.utc)

            task = db.query(Task).filter(Task.id == task_id).first()
            if task is not None:
                task.status = "waiting_approval"
                task.current_node = "pending_agent_review"
                task.result = {
                    "application_status": "pending_agent_review",
                    "document_verification_result": state.get("document_verification_result"),
                    "kyc_result": state.get("kyc_result"),
                    "financial_result": state.get("financial_result"),
                    "fraud_result": state.get("fraud_result"),
                    "eligibility_result": state.get("eligibility_result"),
                    "verification_report": report,
                    "decision_result": state.get("decision_result"),
                    "audit_event_ids": audit_ids,
                }
                task.updated_at = datetime.now(timezone.utc)
            db.commit()

            return {
                "current_stage": "pending_agent_review",
                "execution_status": "waiting_approval",
                "application_status": "pending_agent_review",
                "audit_event_ids": audit_ids,
            }

    def loan_officer_interrupt(state: LoanState) -> LoanState:
        """Pause workflow at LangGraph interrupt() for authorized human loan officer review."""
        task_id = state["task_id"]
        thread_id = state["thread_id"]
        app_id = state["application_id"]
        elig = state.get("eligibility_result") or {}
        reason = "; ".join(elig.get("reasons") or ["Human loan officer review required."])

        with session_factory() as db:
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            assert app_row is not None
            requested_amount = app_row.requested_amount
            app_row.status = "waiting_approval"

            existing = (
                db.query(Approval)
                .filter(Approval.task_id == task_id, Approval.thread_id == thread_id)
                .first()
            )
            if existing is not None:
                approval_id = existing.id
            else:
                agent = db.query(Agent).filter(Agent.name == "Claims Agent").first()
                appr = Approval(
                    task_id=task_id,
                    thread_id=thread_id,
                    requested_by_agent_id=agent.id if agent else None,
                    action_type="loan.disbursement",
                    requested_amount=requested_amount,
                    reason=reason,
                    status="pending",
                )
                db.add(appr)
                db.flush()
                db.add(
                    ApprovalHistory(
                        approval_id=appr.id,
                        task_id=task_id,
                        thread_id=thread_id,
                        officer_id="system:interrupt",
                        officer_role="workflow",
                        decision="pending",
                        reason=reason,
                        note="Paused at LoanGuard loan_officer_interrupt",
                    )
                )
                approval_id = appr.id

            task = db.query(Task).filter(Task.id == task_id).first()
            if task is not None:
                task.status = "waiting_approval"
                task.current_node = "loan_officer_interrupt"
            db.commit()

            _audit(
                db,
                state,
                "Claims Agent",
                "loan_officer_interrupt",
                "loan.approval_request",
                "NEEDS_APPROVAL",
                reason,
                {"approval_id": approval_id, "requested_amount": requested_amount},
                event_type="approval_request",
            )

        human_response = interrupt(
            {
                "approval_id": approval_id,
                "task_id": task_id,
                "thread_id": thread_id,
                "application_id": app_id,
                "amount": requested_amount,
                "reason": reason,
            }
        )
        decision = str((human_response or {}).get("decision", "rejected")).lower()
        officer_username = str((human_response or {}).get("officer_id") or "control.admin")
        reviewer_id = (human_response or {}).get("reviewer_id")
        normalized = (
            "approved"
            if decision == "approved"
            else ("cancelled" if decision == "cancelled" else "rejected")
        )

        with session_factory() as db:
            aid = _audit(
                db,
                state,
                officer_username,
                "loan_officer_interrupt",
                f"loan.approval_{normalized}",
                "ALLOW" if normalized == "approved" else "DENY",
                f"Loan officer {officer_username} {normalized} application #{app_id}",
                {"approval_id": approval_id, "note": (human_response or {}).get("note")},
                event_type="approval_decision",
            )
        return {
            "current_stage": "loan_officer_interrupt",
            "approval_id": approval_id,
            "approval_status": normalized,
            "approved_by_user_id": reviewer_id,
            "execution_status": "running",
            "audit_event_ids": _append_id(state.get("audit_event_ids"), aid),
        }

    def auto_approve_loan(state: LoanState) -> LoanState:
        """Record simulated bank loan sanction reference idempotently."""
        app_id = state["application_id"]
        with session_factory() as db:
            _update_stage(db, state["task_id"], "auto_approve_loan")
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            assert app_row is not None
            decision_res = dict(state.get("decision_result") or {})
            tx_ref = f"SIM-LOAN-{app_row.application_number}"
            decision_res.update(
                {
                    "sanctioned": True,
                    "sanction_reference": tx_ref,
                    "sanctioned_amount": app_row.requested_amount,
                    "is_simulated": True,
                }
            )
            aid = _audit(
                db,
                state,
                "Claims Agent",
                "auto_approve_loan",
                "loan.sanction_simulated",
                "ALLOW",
                f"Simulated loan sanction issued: {tx_ref}",
                decision_res,
                event_type="payment_execution",
            )
            return {
                "current_stage": "auto_approve_loan",
                "decision_result": decision_res,
                "audit_event_ids": _append_id(state.get("audit_event_ids"), aid),
            }

    def finalize_application(state: LoanState) -> LoanState:
        app_id = state["application_id"]
        task_id = state["task_id"]
        decision_res = dict(state.get("decision_result") or {})
        approval_status = state.get("approval_status", "not_required")
        sanctioned = bool(decision_res.get("sanctioned", False))

        if sanctioned:
            app_status = "approved"
            task_status = "completed"
        elif approval_status == "cancelled":
            app_status = "cancelled"
            task_status = "cancelled"
        else:
            app_status = "rejected"
            task_status = "completed"

        with session_factory() as db:
            aid = _audit(
                db,
                state,
                "Claims Agent",
                "finalize_application",
                "loan.finalize_application",
                "ALLOW" if app_status == "approved" else "DENY",
                f"Loan application finalized with status={app_status}",
                {"application_status": app_status, "sanctioned": sanctioned},
                event_type="graph_completion",
            )
            audit_ids = _append_id(state.get("audit_event_ids"), aid)

            history = _append_history(
                state.get("decision_history"),
                agent_name="Claims Agent",
                stage="finalize_application",
                outcome="APPROVED" if app_status == "approved" else ("CANCELLED" if app_status == "cancelled" else "REJECTED"),
                reason=f"Loan application finalized with status={app_status}",
                failed_conditions=[] if app_status == "approved" else list((state.get("eligibility_result") or {}).get("reasons") or []),
                remarks=f"Final workflow status: {app_status}",
            )
            attribution = compute_rejection_attribution(
                decision_history=history,
                application_status=app_status,
                verification_report=state.get("verification_report"),
            )
            final_decision_payload = {
                **decision_res,
                "final_status": app_status,
                "decision_history": history,
                "rejection_attribution": attribution,
            }

            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            if app_row is not None:
                if app_status == "approved":
                    try:
                        enforce_single_approved_loan_and_reject_duplicates(
                            db,
                            app_row,
                            reviewer=str(state.get("officer_id") or "Claims Agent"),
                        )
                    except ValueError as exc:
                        app_status = "rejected"
                        final_decision_payload["sanctioned"] = False
                        final_decision_payload["final_status"] = "rejected"
                        history.append(
                            build_decision_entry(
                                step=len(history) + 1,
                                agent_name="Fraud Check Agent",
                                stage="finalize_application",
                                outcome="REJECTED",
                                reason=str(exc),
                                failed_conditions=[str(exc)],
                                remarks="Blocked duplicate approval.",
                            )
                        )
                        final_decision_payload["decision_history"] = history
                        final_decision_payload["rejection_attribution"] = compute_rejection_attribution(
                            decision_history=history,
                            application_status="rejected",
                            verification_report=state.get("verification_report"),
                        )
                app_row.status = app_status
                app_row.decision_result = final_decision_payload
                app_row.updated_at = datetime.now(timezone.utc)

            task = db.query(Task).filter(Task.id == task_id).first()
            if task is not None:
                task.status = task_status
                task.current_node = "finalize_application"
                task.result = {
                    "application_status": app_status,
                    "document_verification_result": state.get("document_verification_result"),
                    "kyc_result": state.get("kyc_result"),
                    "financial_result": state.get("financial_result"),
                    "fraud_result": state.get("fraud_result"),
                    "eligibility_result": state.get("eligibility_result"),
                    "decision_result": {**decision_res, "final_status": app_status},
                    "approval_status": approval_status,
                    "errors": state.get("errors", []),
                    "audit_event_ids": audit_ids,
                }
                task.updated_at = datetime.now(timezone.utc)
            db.commit()

            return {
                "current_stage": "finalize_application",
                "execution_status": task_status,
                "application_status": app_status,
                "decision_result": {**decision_res, "final_status": app_status},
                "audit_event_ids": audit_ids,
            }

    def quarantine_application(state: LoanState) -> LoanState:
        app_id = state["application_id"]
        task_id = state["task_id"]
        with session_factory() as db:
            aid = _audit(
                db,
                state,
                "SecurityShield",
                "quarantine_application",
                "loan.quarantine_application",
                "DENY",
                "Loan application quarantined by Security Shield",
                state.get("shield_result") or {},
                event_type="graph_completion",
            )
            audit_ids = _append_id(state.get("audit_event_ids"), aid)
            shield_findings = list((state.get("shield_result") or {}).get("findings") or [])
            history = _append_history(
                state.get("decision_history"),
                agent_name="SecurityShield",
                stage="quarantine_application",
                outcome="QUARANTINED",
                reason="Loan application quarantined by Security Shield",
                failed_conditions=shield_findings or ["Security Shield blocked unsafe/prompt-injection document payload."],
                remarks="Blocked at document ingestion; quarantined for security audit.",
            )
            attribution = compute_rejection_attribution(
                decision_history=history,
                application_status="quarantined",
                verification_report=state.get("verification_report"),
            )
            app_row = db.query(LoanApplication).filter(LoanApplication.id == app_id).first()
            if app_row is not None:
                app_row.status = "quarantined"
                app_row.decision_result = {
                    "final_status": "quarantined",
                    "decision_history": history,
                    "rejection_attribution": attribution,
                }
                app_row.updated_at = datetime.now(timezone.utc)
            task = db.query(Task).filter(Task.id == task_id).first()
            if task is not None:
                task.status = "quarantined"
                task.current_node = "quarantine_application"
                task.result = {
                    "application_status": "quarantined",
                    "shield_result": state.get("shield_result"),
                    "errors": state.get("errors", []),
                    "audit_event_ids": audit_ids,
                }
                task.updated_at = datetime.now(timezone.utc)
            db.commit()
            return {
                "current_stage": "quarantine_application",
                "execution_status": "quarantined",
                "application_status": "quarantined",
                "audit_event_ids": audit_ids,
            }

    # --- Conditional Routers ---
    def route_after_docs(state: LoanState) -> str:
        if (state.get("shield_result") or {}).get("blocked"):
            return "quarantine"
        return "kyc"

    def route_after_orchestrator(state: LoanState) -> str:
        route = str((state.get("decision_result") or {}).get("route") or "needs_human_review")
        if route == "agent_review":
            return "agent_review"
        if route == "auto_approve":
            return "auto_approve"
        if route == "reject":
            return "reject"
        return "interrupt"

    def route_after_officer(state: LoanState) -> str:
        if state.get("approval_status") == "approved":
            return "approved"
        return "rejected"

    graph = StateGraph(LoanState)
    graph.add_node("receive_application", receive_application)
    graph.add_node("verify_documents", verify_documents)
    graph.add_node("run_kyc_check", run_kyc_check)
    graph.add_node("assess_financials", assess_financials)
    graph.add_node("screen_fraud", screen_fraud)
    graph.add_node("evaluate_eligibility", evaluate_eligibility)
    graph.add_node("orchestrate_decision", orchestrate_decision)
    graph.add_node("queue_agent_review", queue_agent_review)
    graph.add_node("loan_officer_interrupt", loan_officer_interrupt)
    graph.add_node("auto_approve_loan", auto_approve_loan)
    graph.add_node("finalize_application", finalize_application)
    graph.add_node("quarantine_application", quarantine_application)

    graph.add_edge(START, "receive_application")
    graph.add_edge("receive_application", "verify_documents")
    graph.add_conditional_edges(
        "verify_documents",
        route_after_docs,
        {
            "quarantine": "quarantine_application",
            "kyc": "run_kyc_check",
        },
    )
    graph.add_edge("run_kyc_check", "assess_financials")
    graph.add_edge("assess_financials", "screen_fraud")
    graph.add_edge("screen_fraud", "evaluate_eligibility")
    graph.add_edge("evaluate_eligibility", "orchestrate_decision")
    graph.add_conditional_edges(
        "orchestrate_decision",
        route_after_orchestrator,
        {
            "agent_review": "queue_agent_review",
            "auto_approve": "auto_approve_loan",
            "interrupt": "loan_officer_interrupt",
            "reject": "finalize_application",
        },
    )
    graph.add_edge("queue_agent_review", END)
    graph.add_conditional_edges(
        "loan_officer_interrupt",
        route_after_officer,
        {
            "approved": "auto_approve_loan",
            "rejected": "finalize_application",
        },
    )
    graph.add_edge("auto_approve_loan", "finalize_application")
    graph.add_edge("finalize_application", END)
    graph.add_edge("quarantine_application", END)

    return graph.compile(checkpointer=checkpointer)
