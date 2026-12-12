from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
import yaml


DecisionType = Literal["ALLOW", "DENY", "NEEDS_APPROVAL"]
POLICY_PATH = Path(__file__).resolve().parents[1] / "config" / "policy.yaml"


@dataclass(frozen=True)
class PolicyDecision:
    """Deterministic outcome of evaluating policy.yaml for an agent tool request."""

    decision: DecisionType
    reason: str
    masked_columns: list[str] = field(default_factory=list)
    row_filter: str = "none"
    max_rows: int = 25
    requires_human_approval: bool = False


class PolicyEngine:
    """Deterministic YAML policy evaluator (never delegated to an LLM)."""

    def __init__(self, policy_path: Path | None = None) -> None:
        self.policy_path = policy_path or POLICY_PATH
        self._policy = self._load_policy()

    def _load_policy(self) -> dict[str, Any]:
        with self.policy_path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        if not isinstance(data, dict):
            raise ValueError("policy.yaml root must be a mapping")
        return data

    def reload(self) -> None:
        self._policy = self._load_policy()

    @property
    def raw_policy(self) -> dict[str, Any]:
        return self._policy

    def evaluate(
        self,
        agent_name: str,
        tool_name: str,
        params: dict[str, Any] | None = None,
        verified_approval_id: int | None = None,
    ) -> PolicyDecision:
        """Evaluate agent, tool, payment limits, and data masking rules deterministically."""
        params = params or {}
        agent_perms = self._policy.get("agent_permissions", {}).get(agent_name)
        if not agent_perms:
            return PolicyDecision(
                decision="DENY",
                reason=f"Agent '{agent_name}' has no entry in policy.yaml agent_permissions.",
            )

        denied_tools = set(agent_perms.get("denied_tools", []))
        allowed_tools = set(agent_perms.get("allowed_tools", []))
        if tool_name in denied_tools or tool_name not in allowed_tools:
            return PolicyDecision(
                decision="DENY",
                reason=f"Policy denies '{agent_name}' access to tool '{tool_name}'.",
            )

        # Claim row-level and column-level policy
        claim_rules = self._policy.get("claim_access_rules", {})
        agent_claim_rule = claim_rules.get(agent_name, claim_rules.get("default", {}))
        masked_columns = list(agent_claim_rule.get("masked_columns", []))
        row_filter = str(agent_claim_rule.get("row_filter", "none"))
        max_rows = int(agent_claim_rule.get("max_rows", 25))

        if tool_name == "kyc.read_masked":
            kyc_rules = self._policy.get("kyc_masking_rules", {})
            masked_columns = list(kyc_rules.get("always_mask_columns", []))
            row_filter = "single_customer"
            max_rows = 1

        if tool_name == "payment.request":
            payment_limits = self._policy.get("payment_limits", {})
            allowed_pay_agents = set(payment_limits.get("allowed_agents", []))
            if agent_name not in allowed_pay_agents:
                return PolicyDecision(
                    decision="DENY",
                    reason=f"Agent '{agent_name}' is not allowed to request payments.",
                )

            try:
                amount = float(params.get("amount", 0.0))
            except (TypeError, ValueError):
                return PolicyDecision(
                    decision="DENY",
                    reason="Invalid payment amount supplied.",
                )

            if amount <= 0:
                return PolicyDecision(
                    decision="DENY",
                    reason="Payment amount must be greater than zero.",
                )

            hard_max = float(payment_limits.get("hard_max_amount", 500000.0))
            auto_max = float(payment_limits.get("auto_approve_max_amount", 25000.0))
            if amount > hard_max:
                return PolicyDecision(
                    decision="DENY",
                    reason=f"Payment amount {amount:.2f} exceeds hard policy limit {hard_max:.2f}.",
                )

            if (amount > auto_max or bool(params.get("fraud_flag", False))) and verified_approval_id is None:
                return PolicyDecision(
                    decision="NEEDS_APPROVAL",
                    reason=(
                        f"Payment amount {amount:.2f} exceeds auto-approval threshold "
                        f"{auto_max:.2f} or claim is fraud-flagged; human approval required."
                    ),
                    masked_columns=masked_columns,
                    row_filter=row_filter,
                    max_rows=max_rows,
                    requires_human_approval=True,
                )

        return PolicyDecision(
            decision="ALLOW",
            reason=f"Policy allows '{agent_name}' to execute '{tool_name}'.",
            masked_columns=masked_columns,
            row_filter=row_filter,
            max_rows=max_rows,
            requires_human_approval=False,
        )


@lru_cache
def get_policy_engine() -> PolicyEngine:
    return PolicyEngine()
