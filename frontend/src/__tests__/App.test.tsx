import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from "../api/axiosClient";
import * as healthApi from "../api/healthApi";
import { taskService } from "../api/taskService";

describe("ClaimGuard Dashboard Shell", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    window.history.pushState({}, "", "/");
  });

  it("redirects unauthenticated users to LoginPage", async () => {
    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Sign In to Control Tower/i)).toBeInTheDocument();
    });
  });

  it("renders navigation and displays backend health status when authenticated", async () => {
    localStorage.setItem(TOKEN_STORAGE_KEY, "test-jwt-token");
    localStorage.setItem(
      USER_STORAGE_KEY,
      JSON.stringify({
        username: "control.admin",
        full_name: "Meera Iyer",
        role: "admin",
        team: "Control Tower",
        can_approve: true,
        is_admin: true,
      })
    );

    vi.spyOn(taskService, "getOverview").mockResolvedValue({
      total_claims: 200,
      running_tasks: 1,
      waiting_tasks: 2,
      completed_tasks: 5,
      pending_approvals: 2,
      security_alerts: 1,
      active_agents: 3,
      total_agents: 3,
      audit_chain_valid: true,
    });

    vi.spyOn(healthApi, "fetchHealthStatus").mockResolvedValue({
      status: "healthy",
      service: "ClaimGuard Control Tower",
      version: "0.1.0",
      environment: "development",
      database: "connected",
      checkpointer: "connected",
      timestamp: "2026-12-10T06:00:00Z",
    });

    render(<App />);

    expect(screen.getByText("ClaimGuard Control Tower")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Claims & Loan Desk" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "KYC Validation" })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("healthy")).toBeInTheDocument();
    });

    expect(screen.getAllByText("connected")).toHaveLength(2);
    expect(screen.getByTestId("overview-metrics-grid")).toHaveTextContent("200");
  });

  it("shows an error alert when health check fails", async () => {
    localStorage.setItem(TOKEN_STORAGE_KEY, "test-jwt-token");
    localStorage.setItem(
      USER_STORAGE_KEY,
      JSON.stringify({
        username: "control.admin",
        full_name: "Meera Iyer",
        role: "admin",
        team: "Control Tower",
        can_approve: true,
        is_admin: true,
      })
    );

    vi.spyOn(taskService, "getOverview").mockResolvedValue({
      total_claims: 0,
      running_tasks: 0,
      waiting_tasks: 0,
      completed_tasks: 0,
      pending_approvals: 0,
      security_alerts: 0,
      active_agents: 3,
      total_agents: 3,
      audit_chain_valid: true,
    });
    vi.spyOn(healthApi, "fetchHealthStatus").mockRejectedValue(
      new Error("Network Error")
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Network Error");
    });
  });
});
