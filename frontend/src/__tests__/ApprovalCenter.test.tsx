import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { approvalService } from "../api/approvalService";
import { ApprovalCenter } from "../pages/ApprovalCenter";
import type { ApprovalDetail, EnrichedApproval } from "../types/approvals";

const mockApproval: EnrichedApproval = {
  id: 7,
  task_id: 22,
  thread_id: "clm-thread-tsk-p4",
  requested_by_agent_id: 1,
  action_type: "payment.request",
  requested_amount: 68500,
  reason: "Payment amount 68500.00 exceeds auto-approval threshold 25000.00",
  status: "pending",
  officer_id: null,
  reviewer_id: null,
  reviewer_note: null,
  created_at: "2026-12-10T06:00:00Z",
  decided_at: null,
  claim_id: 40,
  claim_number: "CLM-P4-00040",
  task_status: "waiting_approval",
  current_node: "approval_interrupt",
};

const mockDetail: ApprovalDetail = {
  approval: mockApproval,
  task: {
    id: 22,
    task_code: "TSK-P4TEST",
    thread_id: "clm-thread-tsk-p4",
    workflow_type: "claims",
    agent_id: 1,
    claim_id: 40,
    customer_id: 12,
    status: "waiting_approval",
    current_node: "approval_interrupt",
    payload: {},
    result: null,
    created_by: "claims.analyst",
    created_at: "2026-12-10T06:00:00Z",
    updated_at: "2026-12-10T06:00:00Z",
  },
  claim: {
    id: 40,
    claim_number: "CLM-P4-00040",
    customer_id: 12,
    policy_id: 12,
    claim_type: "health",
    incident_date: "2026-05-01",
    claimed_amount: 69000,
    approved_amount: null,
    description: "Synthetic surgical care claim",
    invoice_number: "INV-P4-00040",
    provider_name: "Apex Synthetic Care Hospital",
    status: "submitted",
    fraud_flag: false,
    fraud_score: 0.12,
    is_duplicate: false,
    submitted_at: "2026-12-10T06:00:00Z",
  },
  risk_results: {
    shield_result: { safe: true, blocked: false, risk_level: "low" },
    policy_result: { valid: true, reason: "Policy is active and within coverage." },
    kyc_result: { verified: true, high_risk: false, reason: "Masked KYC passed." },
    fraud_result: { fraud_alert: false, fraud_score: 0.12, signals: [] },
  },
  history: [
    {
      id: 1,
      approval_id: 7,
      task_id: 22,
      thread_id: "clm-thread-tsk-p4",
      officer_id: "system:interrupt",
      officer_role: "workflow",
      decision: "pending",
      reason: "Above auto-approval limit",
      note: "Paused at LangGraph approval_interrupt",
      created_at: "2026-12-10T06:00:00Z",
    },
  ],
};

describe("ApprovalCenter", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(approvalService, "listOperators").mockResolvedValue([
      {
        id: 4,
        username: "control.admin",
        full_name: "Meera Iyer (Test Admin)",
        role: "admin",
        team: "Control Tower",
        can_approve: true,
      },
      {
        id: 1,
        username: "claims.analyst",
        full_name: "Aarav Mehta (Test Analyst)",
        role: "claims_analyst",
        team: "Claims Team",
        can_approve: false,
      },
    ]);
    vi.spyOn(approvalService, "authenticateOperator").mockResolvedValue({
      token: "mock-operator-jwt",
      username: "control.admin",
      full_name: "Meera Iyer (Test Admin)",
      role: "admin",
      team: "Control Tower",
      can_approve: true,
    });
    vi.spyOn(approvalService, "listApprovals").mockResolvedValue([mockApproval]);
    vi.spyOn(approvalService, "getApprovalDetail").mockResolvedValue(mockDetail);
  });

  it("displays pending approval, claim details, risk results, and durable history", async () => {
    render(
      <MemoryRouter>
        <ApprovalCenter />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("approval-details-panel")).toBeInTheDocument();
    });

    const panel = screen.getByTestId("approval-details-panel");
    expect(panel).toHaveTextContent("CLM-P4-00040");
    expect(panel).toHaveTextContent("68,500");
    expect(panel).toHaveTextContent("Masked KYC passed.");
    expect(panel).toHaveTextContent("Durable Approval History (1)");
  });

  it("submits officer comment and triggers approve resumption", async () => {
    const approveSpy = vi.spyOn(approvalService, "approve").mockResolvedValue({
      approval: { ...mockApproval, status: "approved" },
      task: { ...mockDetail.task, status: "completed", current_node: "complete_task" },
      message: "Decision 'approved' recorded by control.admin and workflow resumed.",
    });

    render(
      <MemoryRouter>
        <ApprovalCenter />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("approval-details-panel")).toBeInTheDocument();
    });

    const commentBox = screen.getByLabelText(/Officer Comments/i);
    fireEvent.change(commentBox, { target: { value: "Verified medical bills" } });
    fireEvent.click(screen.getByRole("button", { name: /Approve & Resume/i }));

    await waitFor(() => {
      expect(approveSpy).toHaveBeenCalledWith(7, {
        reviewer_username: "control.admin",
        note: "Verified medical bills",
      });
    });
  });
});
