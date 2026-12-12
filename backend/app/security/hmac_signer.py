from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.models.governance import UsedNonce


class HmacVerificationError(ValueError):
    """Base error for Checkpoint HMAC response verification failures."""


class TamperedResponseError(HmacVerificationError):
    """Raised when payload hash or HMAC signature does not match."""


class ReplayDetectedError(HmacVerificationError):
    """Raised when a signed Checkpoint response nonce/request_id is replayed or expired."""


class CheckpointSignatureEnvelope(BaseModel):
    """Cryptographic integrity envelope attached to every Checkpoint response."""

    request_id: str
    timestamp: int
    nonce: str
    payload_hash: str
    signature: str


class ToolResponseValidationError(ValueError):
    """Raised when a tool response fails structural schema validation."""


TOOL_OUTPUT_SCHEMAS: dict[str, set[str]] = {
    "claims.read": {"claims", "count"},
    "policy.read": {"policies", "count"},
    "kyc.read_masked": {"customers", "count"},
    "fraud.check": {"signals"},
    "alerts.create": {"alert_id", "created"},
    "payment.request": {"tx_reference", "amount", "status", "is_simulated"},
    "memory.read": {"items"},
    "memory.write": {"memory_id", "stored"},
    "memory.search": {"namespace", "items", "count"},
    "memory.update": {"memory_id", "key"},
    "memory.expire": {"memory_id", "expired"},
    "agent.invoke_fraud": {"claim_id", "fraud_alert", "fraud_score"},
    "agent.invoke_kyc": {"customer_id", "verified", "high_risk"},
}


def validate_tool_output_schema(tool_name: str, data: dict[str, Any] | None) -> None:
    """Validate that tool output matches expected structural keys."""
    if data is None:
        return
    if not isinstance(data, dict):
        raise ToolResponseValidationError(f"Tool '{tool_name}' output must be a dict.")
    required = TOOL_OUTPUT_SCHEMAS.get(tool_name)
    if required and not required.issubset(data.keys()):
        missing = sorted(required - set(data.keys()))
        raise ToolResponseValidationError(
            f"Tool '{tool_name}' output missing required fields: {missing}"
        )


def _canonical_payload_hash(
    tool_name: str,
    decision: str,
    data: dict[str, Any] | None,
) -> str:
    canonical = json.dumps(
        {"tool_name": tool_name, "decision": decision, "data": data},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _compute_hmac(
    request_id: str,
    timestamp: int,
    nonce: str,
    payload_hash: str,
) -> str:
    secret = get_settings().hmac_secret.encode("utf-8")
    message = f"{request_id}:{timestamp}:{nonce}:{payload_hash}".encode("utf-8")
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def sign_checkpoint_response(
    tool_name: str,
    decision: str,
    data: dict[str, Any] | None,
) -> CheckpointSignatureEnvelope:
    """Sign a Checkpoint response with HMAC-SHA256, request_id, timestamp, and nonce."""
    request_id = f"req-{uuid4().hex}"
    timestamp = int(datetime.now(timezone.utc).timestamp())
    nonce = f"nce-{uuid4().hex}"
    payload_hash = _canonical_payload_hash(tool_name, decision, data)
    signature = _compute_hmac(request_id, timestamp, nonce, payload_hash)
    return CheckpointSignatureEnvelope(
        request_id=request_id,
        timestamp=timestamp,
        nonce=nonce,
        payload_hash=payload_hash,
        signature=signature,
    )


def verify_checkpoint_response(
    db: Session | None,
    tool_name: str,
    decision: str,
    data: dict[str, Any] | None,
    envelope: CheckpointSignatureEnvelope | dict[str, Any],
    max_age_seconds: int = 300,
    consume_nonce: bool = True,
) -> bool:
    """Verify Checkpoint HMAC signature, payload hash, freshness, and single-use nonce."""
    try:
        env = (
            envelope
            if isinstance(envelope, CheckpointSignatureEnvelope)
            else CheckpointSignatureEnvelope.model_validate(envelope)
        )
    except ValidationError as exc:
        raise TamperedResponseError(f"Malformed HMAC envelope: {exc}") from exc

    now_ts = int(datetime.now(timezone.utc).timestamp())
    if abs(now_ts - env.timestamp) > max_age_seconds:
        raise ReplayDetectedError("Checkpoint response timestamp expired or out of window.")

    expected_hash = _canonical_payload_hash(tool_name, decision, data)
    if not hmac.compare_digest(env.payload_hash, expected_hash):
        raise TamperedResponseError("Checkpoint response payload hash mismatch (tampering detected).")

    expected_sig = _compute_hmac(env.request_id, env.timestamp, env.nonce, env.payload_hash)
    if not hmac.compare_digest(env.signature, expected_sig):
        raise TamperedResponseError("Checkpoint HMAC signature verification failed.")

    if db is not None and consume_nonce:
        already_used = db.query(UsedNonce).filter(UsedNonce.nonce == env.nonce).first()
        if already_used is not None:
            raise ReplayDetectedError(f"Replay detected: nonce '{env.nonce}' already consumed.")
        db.add(UsedNonce(nonce=env.nonce, request_id=env.request_id))
        db.commit()

    return True
