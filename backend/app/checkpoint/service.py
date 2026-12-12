from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from sqlalchemy.orm import Session

from app.audit.recorder import audit_recorder
from app.checkpoint.badges import BadgeError, check_scope, verify_badge
from app.checkpoint.policy_engine import DecisionType, PolicyEngine, get_policy_engine
from app.memory.store import MemoryGovernanceError
from app.models.workflow import Approval
from app.security.hmac_signer import (
    CheckpointSignatureEnvelope,
    ToolResponseValidationError,
    sign_checkpoint_response,
    validate_tool_output_schema,
)
from app.security.shield import security_shield
from app.tools.registry import tool_registry
import app.tools.implementations  # noqa: F401 - ensure all default tools are registered


@dataclass(frozen=True)
class CheckpointResult:
    """Result returned by the centralized Checkpoint gate."""

    decision: DecisionType
    allowed: bool
    requires_approval: bool
    reason: str
    audit_id: int
    agent_id: int | None
    agent_name: str | None
    tool_name: str
    data: dict[str, Any] | None = None
    signature: CheckpointSignatureEnvelope | None = None


class CheckpointService:
    """Centralized security & policy gate for every agent tool and data request."""

    def __init__(self, policy_engine: PolicyEngine | None = None) -> None:
        self._policy_engine = policy_engine or get_policy_engine()

    @staticmethod
    def _sanitize_params_for_audit(params: dict[str, Any] | None) -> dict[str, Any]:
        if not params:
            return {}
        redacted_keys = {
            "token",
            "password",
            "secret",
            "synthetic_aadhaar",
            "synthetic_pan",
            "submitted_aadhaar",
            "submitted_pan",
            "_checkpoint_db_path",
        }
        return {
            k: ("[REDACTED]" if k in redacted_keys else v)
            for k, v in params.items()
        }

    def authorize_and_execute(
        self,
        db: Session,
        token: str,
        tool_name: str,
        params: dict[str, Any] | None = None,
    ) -> CheckpointResult:
        """Verify badge, scope, tool registration, YAML policy, log audit BEFORE execution, then run if ALLOW."""
        params = params or {}
        safe_params = self._sanitize_params_for_audit(params)

        # 1. Verify JWT Badge
        try:
            badge = verify_badge(db, token)
        except BadgeError as exc:
            audit_entry = audit_recorder.record(
                db=db,
                actor_type="agent",
                actor_id="unverified",
                action=f"tool:{tool_name}",
                resource_type="tool",
                resource_id=tool_name,
                decision="DENY",
                details={"reason": str(exc), "params": safe_params},
            )
            return CheckpointResult(
                decision="DENY",
                allowed=False,
                requires_approval=False,
                reason=str(exc),
                audit_id=audit_entry.id,
                agent_id=None,
                agent_name=None,
                tool_name=tool_name,
            )

        # 2. Validate Registered Tool
        registered_tool = tool_registry.get(tool_name)
        if registered_tool is None:
            reason = f"Tool '{tool_name}' is not registered in Control Tower."
            audit_entry = audit_recorder.record(
                db=db,
                actor_type="agent",
                actor_id=f"agent:{badge.agent_id}",
                action=f"tool:{tool_name}",
                resource_type="tool",
                resource_id=tool_name,
                decision="DENY",
                details={
                    "agent_name": badge.agent_name,
                    "token_id": badge.token_id,
                    "reason": reason,
                    "params": safe_params,
                },
            )
            return CheckpointResult(
                decision="DENY",
                allowed=False,
                requires_approval=False,
                reason=reason,
                audit_id=audit_entry.id,
                agent_id=badge.agent_id,
                agent_name=badge.agent_name,
                tool_name=tool_name,
            )

        # 3. Validate Minimum Required Scope
        if not check_scope(badge, registered_tool.required_scopes):
            reason = (
                f"Agent '{badge.agent_name}' lacks required scope(s) "
                f"{registered_tool.required_scopes} for tool '{tool_name}'."
            )
            audit_entry = audit_recorder.record(
                db=db,
                actor_type="agent",
                actor_id=f"agent:{badge.agent_id}",
                action=f"tool:{tool_name}",
                resource_type="tool",
                resource_id=tool_name,
                decision="DENY",
                details={
                    "agent_name": badge.agent_name,
                    "token_id": badge.token_id,
                    "badge_scopes": badge.scopes,
                    "required_scopes": registered_tool.required_scopes,
                    "reason": reason,
                    "params": safe_params,
                },
            )
            return CheckpointResult(
                decision="DENY",
                allowed=False,
                requires_approval=False,
                reason=reason,
                audit_id=audit_entry.id,
                agent_id=badge.agent_id,
                agent_name=badge.agent_name,
                tool_name=tool_name,
            )

        # 4. Verify genuine DB human approval if approval_id is supplied (never trust raw booleans)
        verified_approval_id: int | None = None
        if tool_name == "payment.request" and params.get("approval_id") is not None:
            approval_row = (
                db.query(Approval)
                .filter(
                    Approval.id == int(params["approval_id"]),
                    Approval.status == "approved",
                )
                .first()
            )
            if approval_row is not None and (
                params.get("thread_id") is None
                or approval_row.thread_id == str(params["thread_id"])
            ):
                verified_approval_id = approval_row.id

        # 5. Evaluate Deterministic YAML Policy
        policy_decision = self._policy_engine.evaluate(
            agent_name=badge.agent_name,
            tool_name=tool_name,
            params=params,
            verified_approval_id=verified_approval_id,
        )

        # 5. Record Tamper-Evident Audit Log BEFORE Executing Any Tool Action
        event_type = (
            "memory_access"
            if tool_name.startswith("memory.")
            else (
                "payment_execution"
                if tool_name == "payment.request"
                else (
                    "agent_communication"
                    if tool_name.startswith("agent.")
                    else "checkpoint_decision"
                )
            )
        )
        audit_entry = audit_recorder.record(
            db=db,
            actor_type="agent",
            actor_id=f"agent:{badge.agent_id}",
            action=f"tool:{tool_name}",
            resource_type="agent_memory" if tool_name.startswith("memory.") else "tool",
            resource_id=str(params.get("memory_id") or params.get("memory_key") or tool_name),
            decision=policy_decision.decision,
            task_id=params.get("task_id"),
            thread_id=params.get("thread_id") or params.get("parent_thread_id"),
            agent_id=badge.agent_name,
            node_name=params.get("node_name") or "checkpoint",
            event_type=event_type,
            reason=policy_decision.reason,
            input_summary=safe_params,
            details={
                "agent_name": badge.agent_name,
                "token_id": badge.token_id,
                "badge_verified": True,
                "reason": policy_decision.reason,
                "row_filter": policy_decision.row_filter,
                "masked_columns": policy_decision.masked_columns,
                "params": safe_params,
            },
        )

        # 6. Enforce ALLOW / DENY / NEEDS_APPROVAL
        if policy_decision.decision != "ALLOW":
            return CheckpointResult(
                decision=policy_decision.decision,
                allowed=False,
                requires_approval=policy_decision.requires_human_approval,
                reason=policy_decision.reason,
                audit_id=audit_entry.id,
                agent_id=badge.agent_id,
                agent_name=badge.agent_name,
                tool_name=tool_name,
            )

        try:
            output = registered_tool.handler(db, params, badge, policy_decision)
        except (MemoryGovernanceError, PermissionError, LookupError, ValueError) as exc:
            deny_audit = audit_recorder.record(
                db=db,
                actor_type="agent",
                actor_id=f"agent:{badge.agent_id}",
                action=f"tool:{tool_name}",
                resource_type="agent_memory" if tool_name.startswith("memory.") else "tool",
                resource_id=str(params.get("memory_id") or params.get("memory_key") or tool_name),
                decision="DENY",
                details={
                    "agent_name": badge.agent_name,
                    "owner_id": params.get("owner_id"),
                    "team": params.get("team"),
                    "reason": str(exc),
                },
            )
            return CheckpointResult(
                decision="DENY",
                allowed=False,
                requires_approval=False,
                reason=str(exc),
                audit_id=deny_audit.id,
                agent_id=badge.agent_id,
                agent_name=badge.agent_name,
                tool_name=tool_name,
            )

        # 7. Validate tool response schema & scan output via Security Shield
        try:
            validate_tool_output_schema(tool_name, output)
        except ToolResponseValidationError as exc:
            return CheckpointResult(
                decision="DENY",
                allowed=False,
                requires_approval=False,
                reason=str(exc),
                audit_id=audit_entry.id,
                agent_id=badge.agent_id,
                agent_name=badge.agent_name,
                tool_name=tool_name,
            )

        if tool_name not in {"agent.invoke_fraud", "agent.invoke_kyc"}:
            shield_check = security_shield.scan_tool_output(tool_name, output, db=db)
            if shield_check.blocked:
                return CheckpointResult(
                    decision="DENY",
                    allowed=False,
                    requires_approval=False,
                    reason=f"Tool output blocked by Security Shield: {'; '.join(shield_check.findings)}",
                    audit_id=audit_entry.id,
                    agent_id=badge.agent_id,
                    agent_name=badge.agent_name,
                    tool_name=tool_name,
                )

        # 8. Sign trusted Checkpoint response with HMAC-SHA256 + request_id + timestamp + nonce
        sig = sign_checkpoint_response(tool_name, "ALLOW", output)
        return CheckpointResult(
            decision="ALLOW",
            allowed=True,
            requires_approval=False,
            reason=policy_decision.reason,
            audit_id=audit_entry.id,
            agent_id=badge.agent_id,
            agent_name=badge.agent_name,
            tool_name=tool_name,
            data=output,
            signature=sig,
        )


checkpoint_service = CheckpointService()
