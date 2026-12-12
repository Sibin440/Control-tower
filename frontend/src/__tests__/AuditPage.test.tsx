import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { auditService } from "../api/auditService";
import { claimsService } from "../api/claimsService";
import { AuditPage } from "../pages/AuditPage";
import type { AuditEvent, WorkflowReplayResponse } from "../types/audit";
import type { WorkflowTask } from "../types/claims";

const mockEvent: AuditEvent = {
  id: 1,
  event_id: "evt-abc123",
  sequence_no: 1,
  task_id: 10,
  thread_id: "clm-thread-tsk-10",
  agent_id: "Claims Agent",
  node_name: "execute_simulated_payment",
  event_type: "payment_execution",
  actor_type: "agent",
  actor_id: "agent:1",
  action: "tool:payment.request",
  resource_type: "tool",
  resource_id: "payment.request",
  decision: "ALLOW",
  reason: "Policy allows 'Claims Agent' to execute 'payment.request'.",
  input_summary: { amount: 14000 },
  output_summary: {},
  details: {},
  prev_hash: "0000000000000000",
  record_hash: "abcdef1234567890",
  created_at: "2026-12-10T06:00:00Z",
};

const mockTask: WorkflowTask = {
  id: 10,
  task_code: "TSK-10",
  thread_id: "clm-thread-tsk-10",
  workflow_type: "claims",
  agent_id: 1,
  claim_id: 5,
  customer_id: 5,
  status: "completed",
  current_node: "complete_task",
  payload: {},
  result: { claim_status: "paid" },
  created_by: "claims.analyst",
  created_at: "2026-12-10T06:00:00Z",
  updated_at: "2026-12-10T06:01:00Z",
};

const mockReplay: WorkflowReplayResponse = {
  thread_id: "clm-thread-tsk-10",
  read_only_replay: true,
  reexecuted_side_effects: false,
  task: mockTask,
  events: [mockEvent],
  approvals: [],
  approval_history: [],
  shield_alerts: [],
  payments: [
    {
      tx_reference: "SIM-PAY-123",
      amount: 14000,
      currency: "INR",
      status: "simulated_completed",
      is_simulated: true,
    },
  ],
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
};

describe("AuditPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(auditService, "listEvents").mockResolvedValue([mockEvent]);
    vi.spyOn(auditService, "verifyChain").mockResolvedValue({
      valid: true,
      records_checked: 1,
      broken_sequence_no: null,
      tamper_type: "valid",
      failure_reason: null,
    });
    vi.spyOn(claimsService, "listTasks").mockResolvedValue([mockTask]);
  });

  it("displays hash verification, timeline events, and event details", async () => {
    render(
      <MemoryRouter>
        <AuditPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("audit-verification-panel")).toHaveTextContent(
        "INTACT & VERIFIED"
      );
    });

    expect(screen.getByTestId("audit-timeline")).toHaveTextContent("payment_execution");
    expect(screen.getByTestId("audit-event-details")).toHaveTextContent("abcdef1234567890");
  });

  it("triggers read-only replay without re-executing side effects", async () => {
    const replaySpy = vi
      .spyOn(auditService, "replayThread")
      .mockResolvedValue(mockReplay);

    render(
      <MemoryRouter>
        <AuditPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Replay Thread/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Replay Thread/i }));

    await waitFor(() => {
      expect(replaySpy).toHaveBeenCalledWith("clm-thread-tsk-10");
    });

    expect(screen.getByTestId("workflow-replay-panel")).toHaveTextContent(
      "re-executed: false"
    );
  });
});
