import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { agentService } from "../api/agentService";
import { approvalService } from "../api/approvalService";
import { auditService } from "../api/auditService";
import { authService } from "../api/authService";
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from "../api/axiosClient";
import { claimsService } from "../api/claimsService";
import { policyService } from "../api/policyService";
import { securityService } from "../api/securityService";
import { taskService } from "../api/taskService";

function seedSession(role: "admin" | "claims_analyst") {
  localStorage.setItem(TOKEN_STORAGE_KEY, `jwt-${role}-phase10`);
  localStorage.setItem(
    USER_STORAGE_KEY,
    JSON.stringify({
      username: role === "admin" ? "control.admin" : "claims.analyst",
      full_name: role === "admin" ? "Meera Iyer" : "Aarav Mehta",
      role,
      team: role === "admin" ? "Control Tower" : "Claims Team",
      can_approve: role === "admin",
      is_admin: role === "admin",
    })
  );
}

describe("Phase 10 Frontend End-to-End Suite", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("FE-1: enforces protected routes and logs into Control Tower", async () => {
    window.history.pushState({}, "", "/claims");
    vi.spyOn(authService, "listOperators").mockResolvedValue([
      {
        id: 4,
        username: "control.admin",
        full_name: "Meera Iyer",
        role: "admin",
        team: "Control Tower",
        can_approve: true,
      },
    ]);
    vi.spyOn(authService, "login").mockResolvedValue({
      token: "phase10-admin-jwt",
      username: "control.admin",
      full_name: "Meera Iyer",
      role: "admin",
      team: "Control Tower",
      can_approve: true,
      is_admin: true,
    });
    vi.spyOn(claimsService, "listClaims").mockResolvedValue([]);
    vi.spyOn(claimsService, "listTasks").mockResolvedValue([]);
    vi.spyOn(claimsService, "listApprovals").mockResolvedValue([]);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Sign In to Control Tower/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Sign In to Control Tower/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Submit Claim to LangGraph Workflow/i)
      ).toBeInTheDocument();
    });
  });

  it("FE-2: integrates Agent Directory with API search and disabled selection guard", async () => {
    seedSession("admin");
    window.history.pushState({}, "", "/agents");
    vi.spyOn(agentService, "getSyntheticSummary").mockResolvedValue({
      users: 4,
      agents: 3,
      customers: 100,
      policies: 150,
      claims: 200,
      watchlist_records: 25,
      is_synthetic_only: true,
    });
    vi.spyOn(agentService, "listAgents").mockResolvedValue({
      items: [
        {
          id: 1,
          name: "Claims Agent",
          owner: "Claims Team",
          description: "Claims orchestration",
          version: "1.0.0",
          status: "active",
          scopes: ["claims:read", "payment:request"],
          workflow_type: "claims",
          workflow_id: "claims_workflow_v1",
          selectable: true,
          created_at: "2026-12-10T06:00:00Z",
          updated_at: "2026-12-10T06:00:00Z",
        },
        {
          id: 3,
          name: "Fraud Check Agent",
          owner: "Fraud Team",
          description: "Anomaly checks",
          version: "1.0.0",
          status: "disabled",
          scopes: ["claims:read:summary"],
          workflow_type: "fraud",
          workflow_id: "fraud_workflow_v1",
          selectable: false,
          created_at: "2026-12-10T06:00:00Z",
          updated_at: "2026-12-10T06:00:00Z",
        },
      ],
      total: 2,
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Claims Agent")).toBeInTheDocument();
    });
    expect(screen.getByText("Fraud Check Agent")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Select Fraud Check Agent/i })
    ).toBeDisabled();
  });

  it("FE-3: submits synthetic claim via Claim Management and renders task outcome", async () => {
    seedSession("claims_analyst");
    window.history.pushState({}, "", "/claims");
    vi.spyOn(claimsService, "listClaims").mockResolvedValue([
      {
        id: 88,
        claim_number: "CLM-P10-FE88",
        customer_id: 1,
        policy_id: 1,
        claim_type: "health",
        incident_date: "2026-08-01",
        claimed_amount: 12000,
        approved_amount: null,
        description: "Outpatient synthetic care",
        invoice_number: "INV-P10-88",
        provider_name: "Aster Clean Clinic",
        status: "submitted",
        fraud_flag: false,
        fraud_score: 0.04,
        is_duplicate: false,
        submitted_at: "2026-12-10T08:00:00Z",
      },
    ]);
    vi.spyOn(claimsService, "listTasks").mockResolvedValue([]);
    vi.spyOn(claimsService, "listApprovals").mockResolvedValue([]);
    const submitSpy = vi
      .spyOn(claimsService, "submitSyntheticClaim")
      .mockResolvedValue({
        task_id: 880,
        task_code: "TSK-P10FE88",
        thread_id: "clm-thread-p10fe88",
        claim_id: 88,
        status: "completed",
        message: "Claim submitted",
      });
    vi.spyOn(claimsService, "getTask").mockResolvedValue({
      id: 880,
      task_code: "TSK-P10FE88",
      thread_id: "clm-thread-p10fe88",
      workflow_type: "claims",
      agent_id: 1,
      claim_id: 88,
      customer_id: 1,
      status: "completed",
      current_node: "complete_task",
      payload: { claim_id: 88 },
      result: {
        claim_status: "paid",
        payment_request: { tx_reference: "SIM-PAY-FE88", amount: 11500, executed: true },
        errors: [],
        audit_event_ids: [1, 2],
      },
      created_by: "claims.analyst",
      created_at: "2026-12-10T08:00:00Z",
      updated_at: "2026-12-10T08:00:05Z",
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/CLM-P10-FE88/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Submit Claim Workflow/i }));

    await waitFor(() => {
      expect(submitSpy).toHaveBeenCalledWith(
        expect.objectContaining({ claim_id: 88, officer_id: "claims.analyst" })
      );
    });
    expect(screen.getByTestId("claim-details-panel")).toHaveTextContent("SIM-PAY-FE88");
  });

  it("FE-4: supports human approval and rejection actions in Approval Center", async () => {
    seedSession("admin");
    window.history.pushState({}, "", "/approvals");

    const pendingApproval = {
      id: 55,
      task_id: 550,
      thread_id: "clm-thread-550",
      requested_by_agent_id: 1,
      action_type: "payment.request",
      requested_amount: 64000,
      reason: "Above auto-approval limit 25000.00",
      status: "pending",
      officer_id: null,
      reviewer_id: null,
      reviewer_note: null,
      created_at: "2026-12-10T08:00:00Z",
      decided_at: null,
      claim_id: 55,
      claim_number: "CLM-P10-55",
      task_status: "waiting_approval",
      current_node: "approval_interrupt",
    };

    vi.spyOn(approvalService, "listOperators").mockResolvedValue([
      {
        id: 4,
        username: "control.admin",
        full_name: "Meera Iyer",
        role: "admin",
        team: "Control Tower",
        can_approve: true,
      },
    ]);
    vi.spyOn(approvalService, "authenticateOperator").mockResolvedValue({
      token: "operator-jwt-p10",
      username: "control.admin",
      full_name: "Meera Iyer",
      role: "admin",
      team: "Control Tower",
      can_approve: true,
    });
    vi.spyOn(approvalService, "listApprovals").mockResolvedValue([pendingApproval]);
    vi.spyOn(approvalService, "getApprovalDetail").mockResolvedValue({
      approval: pendingApproval,
      task: {
        id: 550,
        task_code: "TSK-550",
        thread_id: "clm-thread-550",
        workflow_type: "claims",
        agent_id: 1,
        claim_id: 55,
        customer_id: 1,
        status: "waiting_approval",
        current_node: "approval_interrupt",
        payload: {},
        result: null,
        created_by: "claims.analyst",
        created_at: "2026-12-10T08:00:00Z",
        updated_at: "2026-12-10T08:00:00Z",
      },
      claim: {
        id: 55,
        claim_number: "CLM-P10-55",
        customer_id: 1,
        policy_id: 1,
        claim_type: "health",
        incident_date: "2026-08-01",
        claimed_amount: 64500,
        approved_amount: null,
        description: "Surgery bill",
        invoice_number: "INV-55",
        provider_name: "Fortis Specialty",
        status: "submitted",
        fraud_flag: false,
        fraud_score: 0.05,
        is_duplicate: false,
        submitted_at: "2026-12-10T08:00:00Z",
      },
      risk_results: {},
      history: [],
    });

    const rejectSpy = vi.spyOn(approvalService, "reject").mockResolvedValue({
      approval: { ...pendingApproval, status: "rejected" },
      task: {
        id: 550,
        task_code: "TSK-550",
        thread_id: "clm-thread-550",
        workflow_type: "claims",
        agent_id: 1,
        claim_id: 55,
        customer_id: 1,
        status: "completed",
        current_node: "complete_task",
        payload: {},
        result: { claim_status: "rejected" },
        created_by: "claims.analyst",
        created_at: "2026-12-10T08:00:00Z",
        updated_at: "2026-12-10T08:02:00Z",
      },
      message: "Decision 'rejected' recorded by control.admin and workflow resumed.",
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId("approval-details-panel")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/Officer Comments/i), {
      target: { value: "Missing itemized GST invoice" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Reject$/i }));

    await waitFor(() => {
      expect(rejectSpy).toHaveBeenCalledWith(55, {
        reviewer_username: "control.admin",
        note: "Missing itemized GST invoice",
      });
    });
  });

  it("FE-5: displays live task progress updates via SSE in Activity Monitor", async () => {
    seedSession("admin");
    window.history.pushState({}, "", "/activity");
    vi.spyOn(taskService, "listTasks").mockResolvedValue([]);

    const listeners: Record<string, (ev: MessageEvent) => void> = {};
    let onopenCb: (() => void) | undefined;
    class MockEventSource {
      set onopen(fn: () => void) {
        onopenCb = fn;
      }
      addEventListener(type: string, cb: (ev: MessageEvent) => void) {
        listeners[type] = cb;
      }
      close() {}
    }
    vi.stubGlobal("EventSource", MockEventSource);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId("sse-status-badge")).toBeInTheDocument();
    });

    act(() => {
      onopenCb?.();
      listeners.task_update?.({
        data: JSON.stringify({
          tasks: [
            {
              id: 777,
              task_code: "TSK-P10-SSE",
              thread_id: "clm-thread-p10-sse",
              workflow_type: "claims",
              agent_id: 1,
              claim_id: 19,
              status: "running",
              current_node: "call_fraud",
              updated_at: "2026-12-10T08:05:00Z",
            },
          ],
        }),
      } as MessageEvent);
    });

    await waitFor(() => {
      expect(screen.getByTestId("activity-monitor-table")).toHaveTextContent(
        "TSK-P10-SSE"
      );
    });
    expect(screen.getByTestId("activity-monitor-table")).toHaveTextContent(
      "call_fraud"
    );
  });

  it("FE-6: renders security injection alerts, quarantine records, and masked PII events", async () => {
    seedSession("admin");
    window.history.pushState({}, "", "/security");
    const qEvent = {
      id: 11,
      event_type: "quarantine",
      alert_type: "invisible_unicode",
      severity: "high",
      task_id: 90,
      claim_id: 21,
      source_name: "unicode_smuggle.pdf",
      document_status: "blocked",
      quarantine_status: "quarantined",
      detection_reasons: ["Zero-width Unicode obfuscation characters detected"],
      masked_summary: "Masked summary without raw PII",
      blocked: true,
      created_at: "2026-12-10T08:00:00Z",
    };
    const piiEvent = {
      id: 12,
      event_type: "pii_masking",
      alert_type: "pii_redacted",
      severity: "low",
      task_id: 91,
      claim_id: 22,
      source_name: "claim:22",
      document_status: "sanitized",
      quarantine_status: "none",
      detection_reasons: ["PII masked (synthetic_aadhaar, email)"],
      masked_summary: "Masked synthetic_aadhaar and email",
      blocked: false,
      created_at: "2026-12-10T08:01:00Z",
    };
    vi.spyOn(securityService, "listEvents").mockResolvedValue([qEvent, piiEvent]);
    vi.spyOn(securityService, "listQuarantined").mockResolvedValue([qEvent]);
    vi.spyOn(securityService, "listPiiEvents").mockResolvedValue([piiEvent]);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId("security-alerts-panel")).toHaveTextContent(
        "invisible_unicode"
      );
    });
    expect(screen.getByTestId("quarantined-docs-panel")).toHaveTextContent(
      "unicode_smuggle.pdf"
    );
    expect(screen.getByTestId("pii-masking-panel")).toHaveTextContent(
      "Masked synthetic_aadhaar and email"
    );
  });

  it("FE-7: verifies Black Box audit hash chain and replays workflow read-only", async () => {
    seedSession("admin");
    window.history.pushState({}, "", "/audit");

    const auditEvt = {
      id: 301,
      event_id: "evt-p10-301",
      sequence_no: 1,
      task_id: 95,
      thread_id: "clm-thread-p10-95",
      agent_id: "Claims Agent",
      node_name: "complete_task",
      event_type: "graph_completion",
      actor_type: "agent",
      actor_id: "agent:1",
      action: "claims.complete_task",
      resource_type: "task",
      resource_id: "95",
      decision: "ALLOW",
      reason: "Completed cleanly",
      input_summary: {},
      output_summary: { claim_status: "paid" },
      details: {},
      prev_hash: "0".repeat(64),
      record_hash: "f".repeat(64),
      created_at: "2026-12-10T08:00:00Z",
    };

    vi.spyOn(auditService, "listEvents").mockResolvedValue([auditEvt]);
    vi.spyOn(auditService, "verifyChain").mockResolvedValue({
      valid: true,
      records_checked: 1,
      broken_sequence_no: null,
      tamper_type: "valid",
      failure_reason: null,
    });
    vi.spyOn(claimsService, "listTasks").mockResolvedValue([
      {
        id: 95,
        task_code: "TSK-P10-95",
        thread_id: "clm-thread-p10-95",
        workflow_type: "claims",
        agent_id: 1,
        claim_id: 50,
        customer_id: 10,
        status: "completed",
        current_node: "complete_task",
        payload: {},
        result: { claim_status: "paid" },
        created_by: "claims.analyst",
        created_at: "2026-12-10T08:00:00Z",
        updated_at: "2026-12-10T08:00:05Z",
      },
    ]);
    const replaySpy = vi.spyOn(auditService, "replayThread").mockResolvedValue({
      thread_id: "clm-thread-p10-95",
      read_only_replay: true,
      reexecuted_side_effects: false,
      task: {
        id: 95,
        task_code: "TSK-P10-95",
        thread_id: "clm-thread-p10-95",
        workflow_type: "claims",
        agent_id: 1,
        claim_id: 50,
        customer_id: 10,
        status: "completed",
        current_node: "complete_task",
        payload: {},
        result: { claim_status: "paid" },
        created_by: "claims.analyst",
        created_at: "2026-12-10T08:00:00Z",
        updated_at: "2026-12-10T08:00:05Z",
      },
      events: [auditEvt],
      approvals: [],
      approval_history: [],
      shield_alerts: [],
      payments: [],
      final_outcome: {
        task_status: "completed",
        current_node: "complete_task",
        claim_status: "paid",
      },
      chain_verification: {
        valid: true,
        records_checked: 1,
        broken_sequence_no: null,
        tamper_type: "valid",
        failure_reason: null,
      },
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId("audit-verification-panel")).toHaveTextContent(
        "INTACT & VERIFIED"
      );
    });

    fireEvent.click(screen.getByRole("button", { name: /Replay Thread/i }));

    await waitFor(() => {
      expect(replaySpy).toHaveBeenCalledWith("clm-thread-p10-95");
    });
    expect(screen.getByTestId("workflow-replay-panel")).toHaveTextContent(
      "re-executed: false"
    );
  });

  it("FE-8: renders responsive layout with mobile navigation drawer and role-restricted policy UI", async () => {
    seedSession("claims_analyst");
    window.history.pushState({}, "", "/policy");
    vi.spyOn(policyService, "getPolicy").mockResolvedValue({
      version: "1.0",
      agent_permissions: {},
      claim_access_rules: {},
      kyc_masking_rules: {},
      fraud_access_rules: {},
      payment_limits: {
        currency: "INR",
        allowed_agents: ["Claims Agent"],
        auto_approve_max_amount: 25000,
        hard_max_amount: 500000,
      },
      human_approval_requirements: {
        payment_above_amount: 25000,
        require_approval_when_fraud_flagged: true,
        tools_requiring_conditional_approval: ["payment.request"],
      },
    });

    render(<App />);

    await waitFor(() => {
      expect(
        screen.getByText(/Read-Only \(Admin Required to Edit\)/i)
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText("Open navigation"));
    expect(screen.getByLabelText("Mobile Navigation")).toBeInTheDocument();
  });
});
