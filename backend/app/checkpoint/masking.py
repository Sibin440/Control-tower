from __future__ import annotations

from typing import Any


def mask_pii_value(field_name: str, value: Any, visible_tail: int = 4) -> Any:
    """Mask sensitive PII fields at column level before returning data to agents."""
    if value is None:
        return None
    text = str(value)

    if field_name in {"synthetic_aadhaar", "synthetic_pan"}:
        tail = text[-visible_tail:] if len(text) > visible_tail else text
        return f"MASKED-****-{tail}"

    if field_name == "email" and "@" in text:
        local, domain = text.split("@", 1)
        prefix = local[0] if local else "*"
        return f"{prefix}***@{domain}"

    if field_name == "phone":
        tail = text[-4:] if len(text) >= 4 else "****"
        return f"***-***-{tail}"

    if field_name == "dob":
        return f"{text[:4]}-**-**" if len(text) >= 4 else "****-**-**"

    if field_name in {"address", "description", "customer_name"}:
        return "[MASKED_BY_CHECKPOINT]"

    return "[MASKED]"


def apply_column_masking(row: dict[str, Any], masked_columns: list[str]) -> dict[str, Any]:
    """Return a copy of row with policy-specified columns masked."""
    if not masked_columns:
        return dict(row)
    masked_set = set(masked_columns)
    return {
        key: (mask_pii_value(key, val) if key in masked_set else val)
        for key, val in row.items()
    }


def apply_row_filtering(
    rows: list[dict[str, Any]],
    row_filter: str,
    max_rows: int,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Apply deterministic row-level filtering and row caps defined by policy.yaml."""
    params = params or {}
    if row_filter == "none" or max_rows <= 0:
        return []

    filtered = list(rows)
    if row_filter == "by_claim_or_customer":
        claim_id = params.get("claim_id")
        customer_id = params.get("customer_id")
        if claim_id is not None:
            filtered = [r for r in filtered if r.get("id") == int(claim_id)]
        elif customer_id is not None:
            filtered = [r for r in filtered if r.get("customer_id") == int(customer_id)]
    elif row_filter == "single_customer":
        customer_id = params.get("customer_id")
        if customer_id is not None:
            filtered = [r for r in filtered if r.get("id") == int(customer_id)]
        filtered = filtered[:1]

    return filtered[:max_rows]
