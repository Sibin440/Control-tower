from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.models.governance import AuditLog


GENESIS_HASH = "0" * 64


@dataclass(frozen=True)
class AuditChainVerification:
    """Detailed verification outcome for the tamper-evident SHA-256 audit hash chain."""

    valid: bool
    records_checked: int
    broken_sequence_no: int | None = None
    tamper_type: str = "valid"
    failure_reason: str | None = None


class AuditRecorder:
    """Tamper-evident SHA-256 hash-chained Black Box Recorder for all governance & graph events."""

    def _compute_hash(
        self,
        event_id: str,
        sequence_no: int,
        task_id: int | None,
        thread_id: str | None,
        agent_id: str | None,
        node_name: str | None,
        event_type: str,
        actor_type: str,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        decision: str,
        reason: str,
        input_summary: dict[str, Any],
        output_summary: dict[str, Any],
        details: dict[str, Any],
        prev_hash: str,
        created_at_iso: str,
    ) -> str:
        secret = get_settings().hmac_secret
        payload = json.dumps(
            {
                "event_id": event_id,
                "sequence_no": sequence_no,
                "task_id": task_id,
                "thread_id": thread_id,
                "agent_id": agent_id,
                "node_name": node_name,
                "event_type": event_type,
                "actor_type": actor_type,
                "actor_id": actor_id,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "decision": decision,
                "reason": reason,
                "input_summary": input_summary,
                "output_summary": output_summary,
                "details": details,
                "prev_hash": prev_hash,
                "created_at": created_at_iso,
                "chain_salt": hashlib.sha256(secret.encode("utf-8")).hexdigest()[:16],
            },
            sort_keys=True,
            default=str,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def record(
        self,
        db: Session,
        actor_type: str,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        decision: str,
        details: dict[str, Any] | None = None,
        task_id: int | None = None,
        thread_id: str | None = None,
        agent_id: str | None = None,
        node_name: str | None = None,
        event_type: str | None = None,
        reason: str | None = None,
        input_summary: dict[str, Any] | None = None,
        output_summary: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Append a SHA-256 hash-chained Black Box record and commit immediately."""
        last_entry = db.query(AuditLog).order_by(AuditLog.sequence_no.desc()).first()
        sequence_no = 1 if last_entry is None else last_entry.sequence_no + 1
        prev_hash = GENESIS_HASH if last_entry is None else last_entry.record_hash
        # Truncate sub-second microseconds so SQLite & MySQL DATETIME round-trips preserve exact hash parity.
        now = datetime.now(timezone.utc).replace(microsecond=0)
        clean_details = details or {}
        clean_input = input_summary or {}
        clean_output = output_summary or {}
        resolved_event_id = f"evt-{uuid4().hex[:14]}"
        resolved_task_id = task_id if task_id is not None else clean_details.get("task_id")
        resolved_thread_id = thread_id or clean_details.get("thread_id")
        resolved_agent_id = agent_id or clean_details.get("agent_name") or (
            actor_id if actor_type == "agent" else None
        )
        resolved_node = node_name or clean_details.get("node_name")
        resolved_type = event_type or str(clean_details.get("event_type") or action)
        resolved_reason = reason if reason is not None else str(clean_details.get("reason") or "")

        record_hash = self._compute_hash(
            event_id=resolved_event_id,
            sequence_no=sequence_no,
            task_id=int(resolved_task_id) if isinstance(resolved_task_id, int) else None,
            thread_id=str(resolved_thread_id) if resolved_thread_id else None,
            agent_id=str(resolved_agent_id) if resolved_agent_id else None,
            node_name=str(resolved_node) if resolved_node else None,
            event_type=resolved_type,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            decision=decision,
            reason=resolved_reason,
            input_summary=clean_input,
            output_summary=clean_output,
            details=clean_details,
            prev_hash=prev_hash,
            created_at_iso=now.isoformat(),
        )

        entry = AuditLog(
            event_id=resolved_event_id,
            sequence_no=sequence_no,
            task_id=int(resolved_task_id) if isinstance(resolved_task_id, int) else None,
            thread_id=str(resolved_thread_id) if resolved_thread_id else None,
            agent_id=str(resolved_agent_id) if resolved_agent_id else None,
            node_name=str(resolved_node) if resolved_node else None,
            event_type=resolved_type,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            decision=decision,
            reason=resolved_reason,
            input_summary=clean_input,
            output_summary=clean_output,
            details=clean_details,
            prev_hash=prev_hash,
            record_hash=record_hash,
            created_at=now,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry

    def verify_chain_detailed(self, db: Session) -> AuditChainVerification:
        """
        Verify SHA-256 chain integrity across all records ordered by id/sequence.
        Detects record modification, deletion (sequence gap), reordering, and insertion.
        """
        entries = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
        expected_prev = GENESIS_HASH
        for idx, entry in enumerate(entries, start=1):
            if entry.sequence_no != idx:
                return AuditChainVerification(
                    valid=False,
                    records_checked=idx - 1,
                    broken_sequence_no=entry.sequence_no,
                    tamper_type="deleted_or_reordered",
                    failure_reason=(
                        f"Sequence mismatch at position {idx}: expected sequence_no={idx}, "
                        f"found {entry.sequence_no} (possible deletion, insertion, or reordering)."
                    ),
                )

            if not hmac.compare_digest(entry.prev_hash, expected_prev):
                return AuditChainVerification(
                    valid=False,
                    records_checked=idx - 1,
                    broken_sequence_no=entry.sequence_no,
                    tamper_type="broken_prev_hash",
                    failure_reason=(
                        f"Previous hash mismatch at sequence_no={entry.sequence_no} "
                        "(possible reordering, deletion, or insertion)."
                    ),
                )

            created_at = entry.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)

            expected_hash = self._compute_hash(
                event_id=entry.event_id,
                sequence_no=entry.sequence_no,
                task_id=entry.task_id,
                thread_id=entry.thread_id,
                agent_id=entry.agent_id,
                node_name=entry.node_name,
                event_type=entry.event_type,
                actor_type=entry.actor_type,
                actor_id=entry.actor_id,
                action=entry.action,
                resource_type=entry.resource_type,
                resource_id=entry.resource_id,
                decision=entry.decision,
                reason=entry.reason or "",
                input_summary=entry.input_summary or {},
                output_summary=entry.output_summary or {},
                details=entry.details or {},
                prev_hash=entry.prev_hash,
                created_at_iso=created_at.isoformat(),
            )
            if not hmac.compare_digest(entry.record_hash, expected_hash):
                return AuditChainVerification(
                    valid=False,
                    records_checked=idx - 1,
                    broken_sequence_no=entry.sequence_no,
                    tamper_type="modified_record",
                    failure_reason=(
                        f"Record SHA-256 hash mismatch at sequence_no={entry.sequence_no} "
                        "(record data was modified)."
                    ),
                )
            expected_prev = entry.record_hash

        return AuditChainVerification(
            valid=True,
            records_checked=len(entries),
            broken_sequence_no=None,
            tamper_type="valid",
            failure_reason=None,
        )

    def verify_chain(self, db: Session) -> tuple[bool, int]:
        """Compatibility wrapper returning (valid, records_checked)."""
        res = self.verify_chain_detailed(db)
        return res.valid, res.records_checked


audit_recorder = AuditRecorder()


def verify_audit_chain(db: Session) -> AuditChainVerification:
    """Public helper to verify the tamper-evident Black Box SHA-256 hash chain."""
    return audit_recorder.verify_chain_detailed(db)
