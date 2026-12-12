import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from "../api/axiosClient";
import { authService } from "../api/authService";
import { policyService } from "../api/policyService";
import { taskService } from "../api/taskService";

function setSession(role: "admin" | "claims_analyst") {
  localStorage.setItem(TOKEN_STORAGE_KEY, "mock-jwt-token");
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

describe("Phase 9 Complete Control Tower", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("enforces ProtectedRoute and authenticates via LoginPage", async () => {
    window.history.pushState({}, "", "/activity");
    vi.spyOn(authService, "listOperators").mockResolvedValue([]);
    vi.spyOn(authService, "login").mockResolvedValue({
      token: "new-jwt",
      username: "control.admin",
      full_name: "Meera Iyer",
      role: "admin",
      team: "Control Tower",
      can_approve: true,
      is_admin: true,
    });
    vi.spyOn(taskService, "listTasks").mockResolvedValue([]);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Sign In to Control Tower/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Sign In to Control Tower/i }));

    await waitFor(() => {
      expect(screen.getByText(/Live Activity Monitor/i)).toBeInTheDocument();
    });
  });

  it("updates ActivityMonitorPage live via SSE EventSource", async () => {
    setSession("admin");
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
      if (onopenCb) onopenCb();
      listeners.task_update?.({
        data: JSON.stringify({
          tasks: [
            {
              id: 99,
              task_code: "TSK-SSE-LIVE",
              thread_id: "clm-thread-sse-99",
              workflow_type: "claims",
              agent_id: 1,
              claim_id: 12,
              status: "waiting_approval",
              current_node: "approval_interrupt",
              updated_at: "2026-12-10T07:00:00Z",
            },
          ],
        }),
      } as MessageEvent);
    });

    await waitFor(() => {
      expect(screen.getByTestId("activity-monitor-table")).toHaveTextContent(
        "TSK-SSE-LIVE"
      );
    });
    expect(screen.getByTestId("sse-status-badge")).toHaveTextContent(
      "SSE Live Connected"
    );
  });

  it("prevents non-admin users from editing policy rules and supports mobile navigation", async () => {
    setSession("claims_analyst");
    window.history.pushState({}, "", "/policy");
    vi.spyOn(policyService, "getPolicy").mockResolvedValue({
      version: "1.0",
      agent_permissions: {
        "Claims Agent": {
          allowed_workflows: ["claims"],
          allowed_tools: ["claims.read"],
          denied_tools: ["alerts.create"],
        },
      },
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
      expect(screen.getByText(/Read-Only \(Admin Required to Edit\)/i)).toBeInTheDocument();
    });

    expect(screen.queryByRole("button", { name: /Save Policy Limits/i })).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Auto-Approve Maximum Amount/i)).toBeDisabled();

    // Verify responsive mobile navigation drawer opens cleanly
    fireEvent.click(screen.getByLabelText("Open navigation"));
    expect(screen.getByLabelText("Mobile Navigation")).toBeInTheDocument();
  });
});
