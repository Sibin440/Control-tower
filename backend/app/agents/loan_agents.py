from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

LOAN_AGENT_METADATA: dict[str, dict[str, str]] = {
    "Document Verification Agent": {
        "agent_id": "AGT-004",
        "role": "Document & OCR Verification",
        "stage": "verify_documents",
    },
    "KYC Agent": {
        "agent_id": "AGT-002",
        "role": "KYC & Identity Compliance",
        "stage": "run_kyc_check",
    },
    "Financial Assessment Agent": {
        "agent_id": "AGT-005",
        "role": "Financial & DTI Assessment",
        "stage": "assess_financials",
    },
    "Fraud Check Agent": {
        "agent_id": "AGT-003",
        "role": "Fraud & Anomaly Detection",
        "stage": "screen_fraud",
    },
    "Loan Eligibility Agent": {
        "agent_id": "AGT-006",
        "role": "Bank Policy & Eligibility Underwriting",
        "stage": "evaluate_eligibility",
    },
    "Claims Agent": {
        "agent_id": "AGT-001",
        "role": "Loan Decision Orchestrator",
        "stage": "orchestrate_decision",
    },
    "SecurityShield": {
        "agent_id": "SHIELD-001",
        "role": "Prompt Injection & Payload Quarantine",
        "stage": "quarantine_application",
    },
}


def build_decision_entry(
    *,
    step: int,
    agent_name: str,
    stage: str,
    outcome: str,
    reason: str,
    failed_conditions: list[str] | None = None,
    remarks: str = "",
    agent_id: str | None = None,
    role: str | None = None,
) -> dict[str, Any]:
    """Build a standardized decision history entry for the 6-agent loan workflow."""
    meta = LOAN_AGENT_METADATA.get(agent_name, {})
    return {
        "step": step,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "agent_id": agent_id or meta.get("agent_id", "AGT-000"),
        "agent_name": agent_name,
        "role": role or meta.get("role", "Loan Workflow Agent"),
        "stage": stage,
        "outcome": outcome,
        "reason": reason,
        "failed_conditions": list(failed_conditions or []),
        "remarks": remarks or reason,
    }


def compute_rejection_attribution(
    *,
    decision_history: list[dict[str, Any]],
    application_status: str,
    agent_decision: str | None = None,
    agent_reviewer: str | None = None,
    agent_notes: str | None = None,
    manager_decision: str | None = None,
    manager_reviewer: str | None = None,
    manager_notes: str | None = None,
    verification_report: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """
    Compute structured attribution whenever an application is rejected, quarantined,
    escalated to manager, or flagged by any AI agent.
    """
    report = verification_report or {}
    flagged_outcomes = {"REJECTED", "FLAGGED", "QUARANTINED", "ESCALATED_TO_MANAGER"}
    flagging_entries = [
        entry
        for entry in decision_history
        if str(entry.get("outcome", "")).upper() in flagged_outcomes
    ]

    is_rejected = application_status in {"rejected", "quarantined"}
    is_escalated = application_status == "escalated_to_manager" or agent_decision == "rejected_forwarded"
    has_issues = bool(report) and not bool(report.get("all_requirements_met", True))

    if not (is_rejected or is_escalated or has_issues or flagging_entries):
        return None

    aggregated_failed: list[str] = []
    for entry in flagging_entries:
        for cond in entry.get("failed_conditions") or []:
            if cond and cond not in aggregated_failed:
                aggregated_failed.append(cond)
    for bucket in ("mismatches", "missing_information", "policy_violations"):
        for item in report.get(bucket) or []:
            if item and item not in aggregated_failed:
                aggregated_failed.append(item)

    # Determine primary responsible agent
    if manager_decision == "rejected" and manager_reviewer:
        primary = {
            "agent_id": f"USR-{manager_reviewer}",
            "agent_name": f"{manager_reviewer} (Bank Manager)",
            "stage": "manager_audit",
            "reason": manager_notes or "Bank Manager audit rejected the loan application.",
            "remarks": manager_notes or "Final rejection upheld after manager audit.",
        }
        severity = "rejected"
    elif application_status == "quarantined":
        quarantine_entry = next(
            (e for e in flagging_entries if e.get("outcome") == "QUARANTINED"),
            None,
        )
        primary = {
            "agent_id": (quarantine_entry or {}).get("agent_id", "SHIELD-001"),
            "agent_name": (quarantine_entry or {}).get("agent_name", "SecurityShield"),
            "stage": "quarantine_application",
            "reason": (quarantine_entry or {}).get("reason", "Application quarantined by Security Shield."),
            "remarks": (quarantine_entry or {}).get("remarks", "Blocked due to security/injection policy violation."),
        }
        severity = "quarantined"
    elif is_escalated:
        # Prefer the primary AI flagging agent if present, or human loan agent
        ai_flag = next(
            (
                e
                for e in flagging_entries
                if e.get("agent_id", "").startswith("AGT-") and e.get("agent_id") != "AGT-001"
            ),
            None,
        )
        reviewer_label = f"{agent_reviewer} (Loan Agent)" if agent_reviewer else "Loan Agent"
        primary = {
            "agent_id": f"USR-{agent_reviewer}" if agent_reviewer else (ai_flag or {}).get("agent_id", "AGT-001"),
            "agent_name": reviewer_label if agent_reviewer else (ai_flag or {}).get("agent_name", "Loan Eligibility Agent"),
            "stage": "agent_review",
            "reason": agent_notes or (ai_flag or {}).get("reason") or "Application rejected at agent level and forwarded to Bank Manager.",
            "remarks": agent_notes or (ai_flag or {}).get("remarks") or "Forwarded to Bank Manager for further auditing.",
        }
        severity = "escalated"
    else:
        # AI pipeline rejection or flagging: prioritize specific specialist agent over orchestrator
        specialist = next(
            (
                e
                for e in flagging_entries
                if e.get("agent_id") in {"SHIELD-001", "AGT-004", "AGT-002", "AGT-003", "AGT-005", "AGT-006"}
            ),
            flagging_entries[-1] if flagging_entries else None,
        )
        primary = {
            "agent_id": (specialist or {}).get("agent_id", "AGT-006"),
            "agent_name": (specialist or {}).get("agent_name", "Loan Eligibility Agent"),
            "stage": (specialist or {}).get("stage", "evaluate_eligibility"),
            "reason": (specialist or {}).get("reason") or report.get("summary") or "Validation or policy check failed.",
            "remarks": (specialist or {}).get("remarks") or report.get("summary") or "Review failed validation conditions.",
        }
        severity = "rejected" if is_rejected else "flagged"

    return {
        "is_rejected_or_flagged": True,
        "severity": severity,
        "responsible_agent_id": primary["agent_id"],
        "responsible_agent_name": primary["agent_name"],
        "stage": primary["stage"],
        "rejection_reason": primary["reason"],
        "failed_validation_conditions": aggregated_failed,
        "remarks": primary["remarks"],
        "flagging_agents": [
            {
                "agent_id": e.get("agent_id"),
                "agent_name": e.get("agent_name"),
                "outcome": e.get("outcome"),
                "reason": e.get("reason"),
                "failed_conditions": e.get("failed_conditions") or [],
            }
            for e in flagging_entries
        ],
    }


def enforce_single_approved_loan_and_reject_duplicates(
    db: Session,
    approved_app: Any,
    reviewer: str,
) -> list[str]:
    """
    Ensure an applicant cannot have two approved loans:
    1. Raises ValueError if another loan for the same masked PAN/Aadhaar is already approved.
    2. Automatically rejects any other pending/waiting duplicate applications for the same applicant.
    """
    from sqlalchemy import or_
    from app.audit.recorder import audit_recorder
    from app.models.loan import LoanApplication
    from app.models.workflow import Approval, Task

    existing_approved = (
        db.query(LoanApplication)
        .filter(
            LoanApplication.id != approved_app.id,
            LoanApplication.status == "approved",
            or_(
                LoanApplication.masked_pan == approved_app.masked_pan,
                LoanApplication.masked_aadhaar == approved_app.masked_aadhaar,
            ),
        )
        .first()
    )
    if existing_approved is not None:
        raise ValueError(
            f"Applicant already has an approved loan ({existing_approved.application_number}). "
            "Cannot approve a duplicate loan application."
        )

    pending_statuses = {
        "submitted",
        "running",
        "pending_agent_review",
        "waiting_approval",
        "escalated_to_manager",
    }
    duplicates = (
        db.query(LoanApplication)
        .filter(
            LoanApplication.id != approved_app.id,
            LoanApplication.status.in_(pending_statuses),
            or_(
                LoanApplication.masked_pan == approved_app.masked_pan,
                LoanApplication.masked_aadhaar == approved_app.masked_aadhaar,
            ),
        )
        .all()
    )

    rejected_numbers: list[str] = []
    now = datetime.now(timezone.utc)
    for dup in duplicates:
        reason = (
            f"Automatically rejected because duplicate application {approved_app.application_number} "
            f"for the same applicant was approved by {reviewer}."
        )
        failed_cond = [
            f"Duplicate pending application: {approved_app.application_number} was approved."
        ]
        history = list((dup.decision_result or {}).get("decision_history") or [])
        history.append(
            build_decision_entry(
                step=len(history) + 1,
                agent_name="Fraud Check Agent",
                stage="duplicate_resolution",
                outcome="REJECTED",
                reason=reason,
                failed_conditions=failed_cond,
                remarks="Only one active/approved loan is permitted per applicant.",
            )
        )
        attribution = compute_rejection_attribution(
            decision_history=history,
            application_status="rejected",
            verification_report=dup.verification_report,
        )
        dup.status = "rejected"
        dup.updated_at = now
        dup.decision_result = {
            **(dup.decision_result or {}),
            "sanctioned": False,
            "final_status": "rejected",
            "duplicate_of_approved": approved_app.application_number,
            "decision_history": history,
            "rejection_attribution": attribution,
        }
        if dup.task_id:
            task = db.query(Task).filter(Task.id == dup.task_id).first()
            if task is not None:
                task.status = "completed"
                task.current_node = "auto_rejected_duplicate"
                task.updated_at = now
            pending_apprs = (
                db.query(Approval)
                .filter(Approval.task_id == dup.task_id, Approval.status == "pending")
                .all()
            )
            for appr in pending_apprs:
                appr.status = "rejected"
                appr.decision_note = reason
                appr.decided_at = now
        audit_recorder.record(
            db=db,
            actor_type="agent",
            actor_id="Fraud Check Agent",
            action="loan.duplicate_auto_rejected",
            resource_type="loan_application",
            resource_id=str(dup.id),
            decision="DENY",
            task_id=dup.task_id,
            thread_id=dup.thread_id,
            agent_id="Fraud Check Agent",
            node_name="duplicate_resolution",
            event_type="checkpoint_decision",
            reason=reason,
            details={"approved_application": approved_app.application_number},
        )
        rejected_numbers.append(dup.application_number)

    return rejected_numbers
