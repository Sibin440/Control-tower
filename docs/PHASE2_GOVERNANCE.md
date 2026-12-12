# ClaimGuard Phase 2 — Agent Badges & Governance Checkpoint

## 1. Agent Badges (`app/checkpoint/badges.py`)
Every registered active agent receives a dedicated HS256 JWT badge (`issue_badge`) bound strictly to its registered `agent_id` and minimum required `scopes`. Shared master identities and wildcard (`*`) scopes are prohibited.

Required claims:
- `agent_id`
- `agent_name`
- `scopes`
- `token_id` (also `jti`)
- `issued_at` (also `iat`)
- `expires_at` (also `exp`)

`verify_badge()` rejects:
- Expired tokens (`BadgeExpiredError`)
- Revoked `token_id` entries stored in `revoked_badges` (`BadgeRevokedError`)
- Malformed or tampered JWTs (`BadgeMalformedError`)
- Disabled or unknown agents, or wildcard/escalated scopes (`BadgeUnauthorizedError`)

## 2. Deterministic YAML Policy (`app/config/policy.yaml` & `app/checkpoint/policy_engine.py`)
The policy engine evaluates deterministic rules without involving any LLM:
- `agent_permissions`: Explicit `allowed_tools` and `denied_tools` per agent.
- `claim_access_rules`: Row filtering (`by_claim_or_customer`, `summary_only`) and column masking.
- `kyc_masking_rules`: Mandatory masking of `synthetic_aadhaar`, `synthetic_pan`, `email`, `phone`, `address`, and `dob`.
- `fraud_access_rules`: Alert creation restrictions.
- `payment_limits` & `human_approval_requirements`: Only `Claims Agent` may request simulated payouts; amounts `<= 25,000 INR` (not fraud-flagged) are `ALLOW`, amounts `> 25,000 INR` and `<= 500,000 INR` return `NEEDS_APPROVAL`, and amounts `> 500,000 INR` return `DENY`.

## 3. Centralized Checkpoint (`app/checkpoint/service.py`)
Every tool request passes through `CheckpointService.authorize_and_execute()`:
1. Verify JWT badge (`verify_badge`).
2. Confirm tool is registered in `tool_registry` (`claims.read`, `policy.read`, `kyc.read_masked`, `fraud.check`, `alerts.create`, `payment.request`, `memory.read`, `memory.write`).
3. Verify badge holds required scope (`check_scope`).
4. Evaluate `PolicyEngine.evaluate()` (`ALLOW`, `DENY`, or `NEEDS_APPROVAL`).
5. Persist a hash-chained `AuditLog` record in `audit_logs` **before** executing the tool (`AuditRecorder.record()`).
6. Execute the registered tool handler with row filtering and column masking **only** when the decision is `ALLOW`.

## 4. LangGraph Integration (`app/checkpoint/langgraph_guard.py`)
LangGraph nodes invoke `checkpoint_node_execute(db, state, tool_name, params)` and route using `checkpoint_route_decision(state)` (`allow`, `needs_approval`, `deny`). Conditional edges inspect only the Checkpoint-written `checkpoint_decision` state key and never trust LLM outputs to authorize actions.
