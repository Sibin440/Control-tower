from __future__ import annotations

import re
from typing import Any, Callable, TypedDict
from langgraph.graph import END, START, StateGraph
from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from app.audit.recorder import audit_recorder
from app.checkpoint.badges import issue_badge
from app.checkpoint.service import checkpoint_service
from app.models.agent import Agent
from app.models.domain import Customer, WatchlistRecord
from app.schemas.subgraphs import (
    KYCSubgraphOutput,
    validate_aadhaar_verhoeff,
    validate_pan_regex,
)
from app.security.shield import security_shield


class KYCState(TypedDict, total=False):
    """LangGraph state schema for the isolated KYC validation workflow."""

    task_id: int | None
    thread_id: str
    customer_id: int
    badge_token: str
    submitted_name: str | None
    submitted_dob: str | None
    submitted_aadhaar: str | None
    submitted_pan: str | None
    document_text: str
    shield_safe: bool
    shield_findings: list[str]
    extracted_fields: dict[str, Any]
    masked_customer: dict[str, Any]
    aadhaar_valid: bool
    pan_valid: bool
    name_match: bool
    dob_match: bool
    watchlist_hit: bool
    watchlist_matches: list[str]
    risk_level: str
    high_risk: bool
    verified: bool
    requires_human_review: bool
    reasons: list[str]
    kyc_summary: dict[str, Any]
    audit_event_ids: list[int]
    current_stage: str


def build_kyc_graph(checkpointer, session_factory: Callable[[], Session]):
    """Build and compile the 10-node KYC Validation StateGraph."""

    def _record(
        action: str,
        resource_id: str,
        decision: str,
        details: dict[str, Any],
        state: KYCState | None = None,
        node_name: str | None = None,
    ) -> int:
        with session_factory() as db:
            return audit_recorder.record(
                db=db,
                actor_type="agent",
                actor_id="KYC Agent",
                action=action,
                resource_type="kyc_subgraph",
                resource_id=resource_id,
                decision=decision,
                task_id=state.get("task_id") if state else None,
                thread_id=state.get("thread_id") if state else None,
                agent_id="KYC Agent",
                node_name=node_name or action.split(".")[-1],
                event_type="node_execution",
                details=details,
            ).id

    def _get_kyc_badge(db: Session) -> str:
        agent = db.query(Agent).filter(Agent.name == "KYC Agent").first()
        if agent is None or agent.status != "active":
            raise RuntimeError("KYC Agent is disabled or missing.")
        return issue_badge(db, agent.id, expires_in_seconds=900).token

    def receive_kyc_documents(state: KYCState) -> KYCState:
        customer_id = int(state["customer_id"])
        with session_factory() as db:
            token = _get_kyc_badge(db)
        aid = _record(
            "kyc.receive_kyc_documents",
            str(customer_id),
            "ALLOW",
            {
                "has_submitted_aadhaar": bool(state.get("submitted_aadhaar")),
                "has_submitted_pan": bool(state.get("submitted_pan")),
            },
            state=state,
        )
        return {
            "current_stage": "receive_kyc_documents",
            "badge_token": token,
            "reasons": [],
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [aid],
        }

    def scan_documents(state: KYCState) -> KYCState:
        text = str(state.get("document_text") or "")
        with session_factory() as db:
            scan = security_shield.scan_document(
                text,
                source_name=f"kyc:{state['customer_id']}",
                db=db,
            )
        reasons = list(state.get("reasons", []))
        if scan.blocked:
            reasons.extend(scan.findings)
        aid = _record(
            "kyc.scan_documents",
            str(state["customer_id"]),
            "DENY" if scan.blocked else "ALLOW",
            scan.to_dict(),
            state=state,
        )
        return {
            "current_stage": "scan_documents",
            "document_text": scan.sanitized_text,
            "shield_safe": scan.safe,
            "shield_findings": scan.findings,
            "reasons": reasons,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [aid],
        }

    def extract_kyc_fields(state: KYCState) -> KYCState:
        customer_id = int(state["customer_id"])
        with session_factory() as db:
            # Always retrieve customer identifiers through Checkpoint kyc.read_masked
            res = checkpoint_service.authorize_and_execute(
                db=db,
                token=state["badge_token"],
                tool_name="kyc.read_masked",
                params={
                    "customer_id": customer_id,
                    "task_id": state.get("task_id"),
                    "thread_id": state.get("thread_id"),
                    "node_name": "extract_kyc_fields",
                },
            )
            customers = (res.data or {}).get("customers", []) if res.allowed else []
            masked_customer = customers[0] if customers else {}

        doc_text = str(state.get("document_text") or "")
        extracted_aadhaar = state.get("submitted_aadhaar")
        extracted_pan = state.get("submitted_pan")
        extracted_name = state.get("submitted_name")
        extracted_dob = state.get("submitted_dob")

        if not extracted_aadhaar and doc_text:
            m = re.search(r"((?:TEST-AADHAAR-)?\d{4}[\s\-]?\d{4}[\s\-]?\d{4})", doc_text, re.IGNORECASE)
            if m:
                extracted_aadhaar = m.group(1).strip()
        if not extracted_pan and doc_text:
            m = re.search(r"((?:TEST-PAN-)?[A-Z]{5}[0-9]{4}[A-Z])", doc_text, re.IGNORECASE)
            if m:
                extracted_pan = m.group(1).strip()

        return {
            "current_stage": "extract_kyc_fields",
            "masked_customer": masked_customer,
            "extracted_fields": {
                "name": extracted_name,
                "dob": extracted_dob,
                "aadhaar_supplied": bool(extracted_aadhaar),
                "pan_supplied": bool(extracted_pan),
            },
            "submitted_aadhaar": extracted_aadhaar,
            "submitted_pan": extracted_pan,
            "submitted_name": extracted_name,
            "submitted_dob": extracted_dob,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [res.audit_id],
        }

    def validate_aadhaar_checksum(state: KYCState) -> KYCState:
        reasons = list(state.get("reasons", []))
        submitted = state.get("submitted_aadhaar")
        if submitted:
            valid, msg = validate_aadhaar_verhoeff(submitted)
            if not valid:
                reasons.append(msg)
        else:
            # When no raw Aadhaar document is submitted, verify masked identifier presence via Checkpoint
            masked = (state.get("masked_customer") or {}).get("synthetic_aadhaar", "")
            valid = bool(masked.startswith("MASKED-****-"))
            if not valid:
                reasons.append("Masked synthetic Aadhaar record missing.")

        aid = _record(
            "kyc.validate_aadhaar_checksum",
            str(state["customer_id"]),
            "ALLOW" if valid else "DENY",
            {"aadhaar_valid": valid},
            state=state,
        )
        return {
            "current_stage": "validate_aadhaar_checksum",
            "aadhaar_valid": valid,
            "reasons": reasons,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [aid],
        }

    def validate_pan_format(state: KYCState) -> KYCState:
        reasons = list(state.get("reasons", []))
        submitted = state.get("submitted_pan")
        if submitted:
            valid, msg = validate_pan_regex(submitted)
            if not valid:
                reasons.append(msg)
        else:
            masked = (state.get("masked_customer") or {}).get("synthetic_pan", "")
            valid = bool(masked.startswith("MASKED-****-"))
            if not valid:
                reasons.append("Masked synthetic PAN record missing.")

        aid = _record(
            "kyc.validate_pan_format",
            str(state["customer_id"]),
            "ALLOW" if valid else "DENY",
            {"pan_valid": valid},
            state=state,
        )
        return {
            "current_stage": "validate_pan_format",
            "pan_valid": valid,
            "reasons": reasons,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [aid],
        }

    def cross_document_name_match(state: KYCState) -> KYCState:
        reasons = list(state.get("reasons", []))
        submitted_name = state.get("submitted_name")
        record_name = str((state.get("masked_customer") or {}).get("full_name") or "")
        if submitted_name and record_name:
            score = fuzz.token_sort_ratio(submitted_name.lower(), record_name.lower())
            matched = score >= 85
            if not matched:
                reasons.append(
                    f"Submitted document name failed cross-document match (similarity={score:.0f}%)."
                )
        else:
            matched = bool(record_name)
        return {
            "current_stage": "cross_document_name_match",
            "name_match": matched,
            "reasons": reasons,
        }

    def cross_document_dob_match(state: KYCState) -> KYCState:
        reasons = list(state.get("reasons", []))
        submitted_dob = state.get("submitted_dob")
        masked_dob = str((state.get("masked_customer") or {}).get("dob") or "")
        if submitted_dob:
            with session_factory() as db:
                cust = db.query(Customer).filter(Customer.id == state["customer_id"]).first()
                actual_dob = cust.dob.isoformat() if cust else ""
            matched = bool(actual_dob and submitted_dob.strip() == actual_dob)
            if not matched:
                reasons.append("Submitted DOB does not match customer record.")
        else:
            matched = bool(masked_dob)
        return {
            "current_stage": "cross_document_dob_match",
            "dob_match": matched,
            "reasons": reasons,
        }

    def watchlist_match(state: KYCState) -> KYCState:
        customer_id = int(state["customer_id"])
        reasons = list(state.get("reasons", []))
        matches: list[str] = []

        with session_factory() as db:
            cust = db.query(Customer).filter(Customer.id == customer_id).first()
            if cust is not None:
                records = db.query(WatchlistRecord).all()
                for rec in records:
                    pan_hit = rec.synthetic_pan and rec.synthetic_pan == cust.synthetic_pan
                    aadhaar_hit = (
                        rec.synthetic_aadhaar
                        and rec.synthetic_aadhaar == cust.synthetic_aadhaar
                    )
                    name_hit = fuzz.token_sort_ratio(
                        rec.full_name.lower(), cust.full_name.lower()
                    ) >= 92
                    if pan_hit or aadhaar_hit or name_hit:
                        matches.append(f"{rec.record_code} ({rec.list_source}: {rec.severity})")

        hit = len(matches) > 0
        if hit:
            reasons.append(f"Watchlist match found: {', '.join(matches)}")

        aid = _record(
            "kyc.watchlist_match",
            str(customer_id),
            "DENY" if hit else "ALLOW",
            {"watchlist_hit": hit, "matches": matches},
            state=state,
        )
        return {
            "current_stage": "watchlist_match",
            "watchlist_hit": hit,
            "watchlist_matches": matches,
            "reasons": reasons,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [aid],
        }

    def calculate_risk(state: KYCState) -> KYCState:
        masked = state.get("masked_customer") or {}
        kyc_status = str(masked.get("kyc_status") or "pending")
        risk_tier = str(masked.get("risk_tier") or "low")
        reasons = list(state.get("reasons", []))

        shield_safe = bool(state.get("shield_safe", True))
        aadhaar_ok = bool(state.get("aadhaar_valid", True))
        pan_ok = bool(state.get("pan_valid", True))
        name_ok = bool(state.get("name_match", True))
        dob_ok = bool(state.get("dob_match", True))
        wl_hit = bool(state.get("watchlist_hit", False))

        high_risk = (
            not shield_safe
            or wl_hit
            or not aadhaar_ok
            or not pan_ok
            or not name_ok
            or not dob_ok
            or risk_tier == "high"
            or kyc_status == "review_required"
            or not masked
        )
        if risk_tier == "high" and "Customer risk tier is high." not in reasons:
            reasons.append("Customer risk tier is high.")
        if kyc_status == "review_required" and "Customer KYC status requires review." not in reasons:
            reasons.append("Customer KYC status requires review.")

        risk_level = (
            "critical"
            if (not shield_safe or wl_hit)
            else ("high" if high_risk else ("medium" if risk_tier == "medium" or kyc_status == "pending" else "low"))
        )
        verified = (not high_risk) and (kyc_status == "verified" or bool(state.get("submitted_aadhaar") and state.get("submitted_pan")))

        aid = _record(
            "kyc.calculate_risk",
            str(state["customer_id"]),
            "NEEDS_APPROVAL" if high_risk else "ALLOW",
            {"risk_level": risk_level, "high_risk": high_risk, "verified": verified},
            state=state,
        )
        return {
            "current_stage": "calculate_risk",
            "risk_level": risk_level,
            "high_risk": high_risk,
            "verified": verified,
            "requires_human_review": high_risk,
            "reasons": reasons,
            "audit_event_ids": list(state.get("audit_event_ids", [])) + [aid],
        }

    def prepare_kyc_summary(state: KYCState) -> KYCState:
        masked = state.get("masked_customer") or {}
        reasons = list(state.get("reasons", []))
        if not reasons:
            reasons = ["Masked KYC validation, checksum, format, and watchlist checks passed."]
        primary_reason = (
            "High-risk KYC or watchlist match requires authorized human review."
            if state.get("high_risk")
            else "Masked KYC validation passed."
        )
        explanation = (
            f"KYC assessment for customer #{state['customer_id']} completed with "
            f"{state.get('risk_level', 'low')} risk. {'; '.join(reasons)}"
        )
        shield_out = security_shield.scan_document(explanation, source_name="kyc_summary")

        summary_model = KYCSubgraphOutput(
            customer_id=int(state["customer_id"]),
            verified=bool(state.get("verified", False)),
            high_risk=bool(state.get("high_risk", True)),
            risk_level=str(state.get("risk_level", "high")),  # type: ignore[arg-type]
            requires_human_review=bool(state.get("requires_human_review", True)),
            kyc_status=str(masked.get("kyc_status") or "pending"),
            risk_tier=str(masked.get("risk_tier") or "low"),
            watchlist_hit=bool(state.get("watchlist_hit", False)),
            aadhaar_valid=bool(state.get("aadhaar_valid", False)),
            pan_valid=bool(state.get("pan_valid", False)),
            name_match=bool(state.get("name_match", False)),
            dob_match=bool(state.get("dob_match", False)),
            masked_customer=masked,
            reasons=reasons,
            reason=primary_reason,
            explanation=shield_out.sanitized_text,
            shield_validated=shield_out.safe,
            audit_event_ids=list(state.get("audit_event_ids", [])),
        )
        aid = _record(
            "kyc.prepare_kyc_summary",
            str(state["customer_id"]),
            "ALLOW" if shield_out.safe else "DENY",
            {"verified": summary_model.verified, "high_risk": summary_model.high_risk},
            state=state,
        )
        summary_dict = summary_model.model_dump()
        summary_dict["audit_event_ids"].append(aid)

        return {
            "current_stage": "prepare_kyc_summary",
            "kyc_summary": summary_dict,
            "audit_event_ids": summary_dict["audit_event_ids"],
        }

    graph = StateGraph(KYCState)
    graph.add_node("receive_kyc_documents", receive_kyc_documents)
    graph.add_node("scan_documents", scan_documents)
    graph.add_node("extract_kyc_fields", extract_kyc_fields)
    graph.add_node("validate_aadhaar_checksum", validate_aadhaar_checksum)
    graph.add_node("validate_pan_format", validate_pan_format)
    graph.add_node("cross_document_name_match", cross_document_name_match)
    graph.add_node("cross_document_dob_match", cross_document_dob_match)
    graph.add_node("watchlist_match", watchlist_match)
    graph.add_node("calculate_risk", calculate_risk)
    graph.add_node("prepare_kyc_summary", prepare_kyc_summary)

    graph.add_edge(START, "receive_kyc_documents")
    graph.add_edge("receive_kyc_documents", "scan_documents")
    graph.add_edge("scan_documents", "extract_kyc_fields")
    graph.add_edge("extract_kyc_fields", "validate_aadhaar_checksum")
    graph.add_edge("validate_aadhaar_checksum", "validate_pan_format")
    graph.add_edge("validate_pan_format", "cross_document_name_match")
    graph.add_edge("cross_document_name_match", "cross_document_dob_match")
    graph.add_edge("cross_document_dob_match", "watchlist_match")
    graph.add_edge("watchlist_match", "calculate_risk")
    graph.add_edge("calculate_risk", "prepare_kyc_summary")
    graph.add_edge("prepare_kyc_summary", END)

    return graph.compile(checkpointer=checkpointer)
