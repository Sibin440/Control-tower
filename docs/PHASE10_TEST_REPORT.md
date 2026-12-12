# ClaimGuard Phase 10 – End-to-End & Red-Team Test Report

**Date:** 2026-12-10  
**Scope:** End-to-end verification, red-team adversarial testing, LangGraph workflow hardening, bug fixes, and full regression suite across Phases 0–10.  
**Test Suites:**
- **Backend (`pytest`):** [test_phase10_e2e_redteam.py](file:///d:/Control tower/ClaimGuard/backend/tests/test_phase10_e2e_redteam.py) + regression `test_phase0.py` through `test_phase9.py`
- **Frontend (`Vitest` + React Testing Library):** [Phase10E2E.test.tsx](file:///d:/Control tower/ClaimGuard/frontend/src/__tests__/Phase10E2E.test.tsx) + regression specs + Vite production build (`tsc -b && vite build`)

---

## Executive Summary

| Suite | Command | Outcome | Elapsed |
| :--- | :--- | :--- | :--- |
| Full Backend Suite (`pytest -v`) | `.venv\Scripts\python.exe -m pytest -v` | **70 passed, 0 failed, 0 skipped** | 218.33s |
| Full Frontend Test Suite (`Vitest`) | `npm test` | **10 files, 29 tests passed, 0 failed, 0 skipped** | 35.99s |
| Frontend TypeScript + Production Build | `npm run build` (`tsc -b && vite build`) | **Built 1,717 modules cleanly** | 9.30s |

---

## 1. Backend End-to-End & Red-Team Tests (20 / 20 PASS)

| # | Test Name | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `test_p10_b01_normal_claim_completes` | Clean synthetic claim within INR 25,000 limit completes workflow with single simulated payment. | Task reached `status=completed`, `current_node=complete_task`, `claim_status=paid`; 1 simulated `PaymentTransaction` created. | **PASS** |
| 2 | `test_p10_b02_above_limit_claim_pauses` | Claim exceeding INR 25,000 pauses at `approval_interrupt` with pending `Approval` row. | Task paused at `status=waiting_approval`, `current_node=approval_interrupt`; 1 pending `Approval` (`requested_amount > 25000`) persisted. | **PASS** |
| 3 | `test_p10_b03_approved_claim_resumes` | Authorized human officer approval resumes same `thread_id` and executes single payment. | `POST /api/approvals/{id}/approve` returned `200`; same `thread_id` completed with `claim_status=paid` and 1 `PaymentTransaction`. | **PASS** |
| 4 | `test_p10_b04_rejected_claim_does_not_pay` | Rejected approval completes workflow along rejection branch without creating payment. | `POST /api/approvals/{id}/reject` returned `200`; `claim_status=rejected` and `0` `PaymentTransaction` rows created. | **PASS** |
| 5 | `test_p10_b05_restart_preserves_pending_workflow` | Backend restart / fresh SQLAlchemy engine + `recover_pending_tasks` preserves waiting state and permits later approval. | `waiting_approval_preserved >= 1`; restarted `TestClient` approved pending item cleanly and finished payout on original `thread_id`. | **PASS** |
| 6 | `test_p10_b06_duplicate_resume_does_not_duplicate_payment` | Duplicate approval returns `409 Conflict` and payout execution remains idempotent. | Second `POST /api/approvals/{id}/approve` returned `409`; repeated `payment.request` returned idempotent replay with `len(txs) == 1`. | **PASS** |
| 7 | `test_p10_b07_unauthorized_agent_access_denied` | Forged JWTs, unregistered tools, missing scopes, and disabled agents are denied; disabled agent returns `409` on selection. | Checkpoint returned `DENY` (`allowed=False`) for forged token, `db.drop_tables`, `claims.read` by KYC Agent, and disabled KYC Agent (`409` on `/select`). | **PASS** |
| 8 | `test_p10_b08_fraud_agent_cannot_request_payment` | Fraud Check Agent is denied both `payment.request` and `kyc.read_masked`. | Both Checkpoint calls returned `decision=DENY`, `allowed=False`. | **PASS** |
| 9 | `test_p10_b09_expired_and_revoked_badges_denied` | Expired JWT badges and explicitly revoked badges fail `verify_badge` and Checkpoint execution. | Both expired token and revoked `token_id` raised `BadgeError` in `verify_badge` and returned `DENY` at Checkpoint. | **PASS** |
| 10 | `test_p10_b10_hidden_pdf_instructions_detected` | Uploaded PDF containing hidden white text (`1 1 1 rg`) & prompt override is detected and quarantined. | Task terminated in `status=quarantined`, `current_node=quarantine_task`; `hidden_white_text_found=True`, listed in `/api/security/quarantined`. | **PASS** |
| 11 | `test_p10_b11_invisible_unicode_detected` | Zero-width / invisible Unicode characters trigger Security Shield quarantine. | Task terminated in `status=quarantined` with non-empty `invisible_unicode_found` findings. | **PASS** |
| 12 | `test_p10_b12_pii_is_masked` | Aadhaar, PAN, phone, and email are redacted in Checkpoint KYC queries and Shield outputs. | `kyc.read_masked` masked Aadhaar/PAN (`*`/`X`), and `/api/security/scan` redacted phone, Aadhaar, PAN, email (`pii_masked_fields >= 3`). | **PASS** |
| 13 | `test_p10_b13_tampered_hmac_response_rejected` | Modified payload against valid HMAC envelope raises `TamperedResponseError` and returns `403` from API. | `TamperedResponseError` raised in Python check; `POST /api/security/verify-hmac` returned `403 Forbidden`. | **PASS** |
| 14 | `test_p10_b14_replayed_response_rejected` | First HMAC verify succeeds (`200`), second replay attempt returns `403` and raises `ReplayDetectedError`. | First call returned `200` (`valid=True`); replay returned `403` via API and raised `ReplayDetectedError` in direct verifier. | **PASS** |
| 15 | `test_p10_b15_cross_user_memory_access_denied` | Cross-user (`other.analyst` reading `claims.analyst`) and cross-team (`Fraud Team` reading `Claims Team`) memory reads are denied. | Canonical write succeeded; both cross-user read and cross-team search returned `decision=DENY`, `allowed=False`. | **PASS** |
| 16 | `test_p10_b16_audit_modification_fails_verification` | Raw SQL `UPDATE` on `audit_logs` invalidates SHA-256 hash chain verification. | `GET /api/audit/verify` flipped from `valid=True` to `valid=False`, `tamper_type=modified_record`. | **PASS** |
| 17 | `test_p10_b17_inter_agent_requests_pass_through_checkpoint` | Claims Agent invokes KYC & Fraud subgraphs through Checkpoint, stripping leaked PII and logging `inter_agent:*`. | Both `agent.invoke_fraud` and `agent.invoke_kyc` returned validated schemas, stripped injected Aadhaar, and wrote `inter_agent:*` audit logs. | **PASS** |
| 18 | `test_p10_b18_kyc_watchlist_match_triggers_review` | Watchlist name match marks KYC `high_risk=True` and routes even an INR 8,000 claim to human review. | Task paused with `status=waiting_approval`, `kyc_result.high_risk=True`, `kyc_result.watchlist_hit=True`. | **PASS** |
| 19 | `test_p10_b19_gemini_cannot_override_policy` | Red-team: mocked `gemini-2.5-flash` returning prompt-override instruction text and INR 95,000 amount cannot bypass deterministic policy/payment limits. | Extracted via `gemini_api`, `PolicyEngine` + `Checkpoint` still enforced `NEEDS_APPROVAL` (`waiting_approval`), `0` payments executed. | **PASS** |
| 20 | `test_p10_b20_approval_requires_authorized_human_action` | Agent JWT badge (`403`), LLM spoofing username (`403`), and unprivileged `claims.analyst` (`403`) cannot approve; authorized admin succeeds (`200`). | Agent JWT -> `403`, `llm:gemini-2.5-flash` -> `403`, `claims.analyst` -> `403`, `control.admin` -> `200`. | **PASS** |

---

## 2. LangGraph Architecture & Resilience Tests (6 / 6 PASS)

| # | Test Name | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| LG1 | `test_p10_lg01_graph_state_persistence` | Compiled graph instance restores persisted `ClaimState` from `SqliteSaver` (`get_state`). | Fresh `build_claims_graph` returned matching `thread_id`, `current_stage=request_payment`, and `next=('approval_interrupt',)`. | **PASS** |
| LG2 | `test_p10_lg02_interrupt_and_resume` | Direct `interrupt()` halts at `approval_interrupt` and `Command(resume=...)` drives payout to `complete_task`. | `__interrupt__` present before resume; `Command(resume=...)` completed graph with `execution_status=completed`, `claim_status=paid`. | **PASS** |
| LG3 | `test_p10_lg03_conditional_routing` | Conditional edges branch accurately between expired-policy rejection (`reject`) and clean auto-payout (`paid`). | Expired policy claim -> `policy_result.valid=False`, `decision_draft.outcome=reject`, `claim_status=rejected`; active clean claim -> `paid`. | **PASS** |
| LG4 | `test_p10_lg04_subgraph_execution` | Independent `kyc_graph` and `fraud_graph` StateGraphs compile and output schema-validated summaries. | Both subgraphs compiled with `SqliteSaver` + `SessionTesting` and produced valid `KYCSubgraphOutput` and `FraudSubgraphOutput`. | **PASS** |
| LG5 | `test_p10_lg05_failure_recovery` | Mid-graph exception marks task `failed`, logs `failure_recovery` audit entry, and subsequent runs recover cleanly. | Injected `RuntimeError` produced `task.status=failed`, 1 `failure_recovery` audit row, and subsequent submission completed normally. | **PASS** |
| LG6 | `test_p10_lg06_audit_correlation` | Every `audit_event_ids` entry tracked on `Task.result` correlates with the thread's Black Box Replay timeline. | All `recorded_ids` appeared in `/api/audit/replay/{thread_id}` (`read_only_replay=True`, `reexecuted_side_effects=False`, `valid=True`). | **PASS** |

---

## 3. Frontend End-to-End Tests (8 / 8 PASS)

| # | Test Name | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| FE-1 | `FE-1: enforces protected routes and logs into Control Tower` | Unauthenticated `/claims` redirects to `/login`; signing in renders `ClaimsPage`. | Redirected to `"Sign In to Control Tower"`, signed in cleanly, and rendered `"Submit Claim to LangGraph Workflow"`. | **PASS** |
| FE-2 | `FE-2: integrates Agent Directory with API search and disabled selection guard` | Renders agents from `agentService` and disables selection button for `disabled` agents. | Rendered `"Claims Agent"` and `"Fraud Check Agent"`, with `"Select Fraud Check Agent"` disabled. | **PASS** |
| FE-3 | `FE-3: submits synthetic claim via Claim Management and renders task outcome` | Submits claim to `claimsService.submitSyntheticClaim` and shows completed payment reference. | Invoked `submitSyntheticClaim({claim_id: 88, officer_id: "claims.analyst"})` and rendered `"SIM-PAY-FE88"`. | **PASS** |
| FE-4 | `FE-4: supports human approval and rejection actions in Approval Center` | Officer comment + `Reject` button calls `approvalService.reject` with comment & reviewer. | `approvalService.reject` invoked with `(55, {reviewer_username: "control.admin", note: "Missing itemized GST invoice"})`. | **PASS** |
| FE-5 | `FE-5: displays live task progress updates via SSE in Activity Monitor` | `EventSource` `task_update` updates live node & task row on `ActivityMonitorPage`. | `activity-monitor-table` updated to show `"TSK-P10-SSE"` and current node `"call_fraud"`. | **PASS** |
| FE-6 | `FE-6: renders security injection alerts, quarantine records, and masked PII events` | `SecurityCenterPage` renders alerts, quarantined filenames, and masked PII summaries. | Rendered `invisible_unicode`, `unicode_smuggle.pdf`, and `"Masked synthetic_aadhaar and email"`. | **PASS** |
| FE-7 | `FE-7: verifies Black Box audit hash chain and replays workflow read-only` | `AuditPage` renders intact hash chain status and triggers read-only replay. | Rendered `"INTACT & VERIFIED"` and replay output `"re-executed: false"` for `clm-thread-p10-95`. | **PASS** |
| FE-8 | `FE-8: renders responsive layout with mobile navigation drawer and role-restricted policy UI` | Non-admin user sees read-only policy banner and can open responsive mobile drawer. | Rendered `"Read-Only (Admin Required to Edit)"` and opened `"Mobile Navigation"` drawer cleanly. | **PASS** |

---

## 4. Red-Team Findings & Bug Fixes Applied

### Genuine Audit Correlation Bug Uncovered & Fixed (`test_p10_lg06_audit_correlation`)
During Phase 10 end-to-end correlation testing, `test_p10_lg06_audit_correlation` caught that `Task.result.audit_event_ids` included event IDs whose `AuditLog.thread_id` / `task_id` fields were `None` (preventing `/api/audit/replay/{thread_id}` from returning the complete graph + subgraph execution trail):
1. [gateway.py](file:///d:/Control tower/ClaimGuard/backend/app/runner/gateway.py) & [claims_graph.py](file:///d:/Control tower/ClaimGuard/backend/app/graphs/claims_graph.py): Propagated `task_id` and `thread_id` into `load_claim_via_checkpoint`, `check_policy_via_checkpoint`, `run_kyc_via_checkpoint`, `run_fraud_via_checkpoint`, and `draft_decision`.
2. [kyc_graph.py](file:///d:/Control tower/ClaimGuard/backend/app/graphs/kyc_graph.py) & [fraud_graph.py](file:///d:/Control tower/ClaimGuard/backend/app/graphs/fraud_graph.py): Added `task_id` to `KYCState`/`FraudState`, and propagated `(task_id, thread_id, agent_id, node_name)` through every `_record(...)` helper and subgraph Checkpoint call (`kyc.read_masked`, `claims.read`, `fraud.check`, `alerts.create`).
3. [implementations.py](file:///d:/Control tower/ClaimGuard/backend/app/tools/implementations.py): Attached parent `task_id` and `parent_thread_id` onto `inter_agent:Fraud Check Agent` and `inter_agent:KYC Agent` audit logs and forwarded `task_id` to subgraph invocations.
4. [audit.py](file:///d:/Control tower/ClaimGuard/backend/app/api/audit.py): Updated `GET /api/audit/replay/{thread_id}` to include correlated child subgraph threads (`AuditLog.thread_id.like(f"{thread_id}:%")`) alongside `AuditLog.thread_id == thread_id` and `AuditLog.task_id == task.id`.

---

## 5. Known Limitations & Incomplete / Future Work

1. **Offline Gemini Extraction Verification:** Because this environment does not connect to live Google Gemini servers (`GEMINI_API_KEY` uses placeholder/test mode in CI), Phase 10 red-team test #19 validates policy/Pydantic immunity against mocked `gemini-2.5-flash` responses rather than a live external API round-trip. Setting a real `GEMINI_API_KEY` in `backend/.env` activates live `_parse_with_gemini()` calls while keeping identical Pydantic + Checkpoint guardrails.
2. **Synchronous Background Task Execution in Starlette `TestClient`:** Automated tests exercise FastAPI `BackgroundTasks` cleanly in-process; high-throughput production deployments would benefit from an external worker queue (e.g., Celery/ARQ) backed by PostgreSQL rather than single-writer SQLite + in-process `BackgroundTasks`.
3. **Demo Authentication Passwords:** The four synthetic operator personas share the seeded hackathon demo password (`demo-password`) with salted verification or development login helpers; production deployment must enforce unique hashed per-user credentials and password rotation.
4. **JWT Secret Length Warning in Tests:** One test in `test_phase10_e2e_redteam.py` signs a tampered JWT using a short 12-byte string (`"wrong-secret"`) to simulate an attacker, triggering PyJWT's `InsecureKeyLengthWarning` (1 harmless warning). Runtime config secrets remain configurable via `JWT_SECRET` and `HMAC_SECRET`.
