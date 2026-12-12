import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { memoryService } from "../api/memoryService";
import { MemoryMonitor } from "../pages/MemoryMonitor";
import type { MemoryAccessEvent, MemoryRecord } from "../types/memory";

const mockRecords: MemoryRecord[] = [
  {
    id: 1,
    memory_id: "mem-111222",
    namespace: "team:claims_team/user:claims.analyst/agent:1",
    team: "Claims Team",
    owner_id: "claims.analyst",
    agent_id: 1,
    key: "claim_outcome_10",
    value: { claim_id: 10, final_status: "paid", provider_name: "Apex Care" },
    sensitivity: "internal",
    source_task_id: 5,
    is_expired: false,
    expires_at: "2027-01-01T00:00:00Z",
    created_at: "2026-12-10T06:00:00Z",
    updated_at: "2026-12-10T06:00:00Z",
  },
  {
    id: 2,
    memory_id: "mem-333444",
    namespace: "team:claims_team/user:claims.analyst/agent:1",
    team: "Claims Team",
    owner_id: "claims.analyst",
    agent_id: 1,
    key: "restricted_team_note",
    value: { redacted: "[RESTRICTED_VALUE_HIDDEN]" },
    sensitivity: "restricted",
    source_task_id: 6,
    is_expired: false,
    expires_at: null,
    created_at: "2026-12-10T06:05:00Z",
    updated_at: "2026-12-10T06:05:00Z",
  },
];

const mockHistory: MemoryAccessEvent[] = [
  {
    id: 1,
    sequence_no: 18,
    actor_id: "agent:1",
    action: "tool:memory.write",
    resource_id: "claim_outcome_10",
    decision: "ALLOW",
    details: {},
    created_at: "2026-12-10T06:00:00Z",
  },
];

describe("MemoryMonitor", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(memoryService, "listMemory").mockResolvedValue(mockRecords);
    vi.spyOn(memoryService, "listAccessHistory").mockResolvedValue(mockHistory);
  });

  it("displays authorized namespaces, memory details, and access history", async () => {
    render(
      <MemoryRouter>
        <MemoryMonitor />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("memory-details-panel")).toHaveTextContent(
        "mem-111222"
      );
    });

    expect(screen.getByTestId("memory-details-panel")).toHaveTextContent("Apex Care");
    expect(screen.getByTestId("memory-access-history")).toHaveTextContent(
      "tool:memory.write"
    );
  });

  it("never reveals restricted memory values in UI", async () => {
    render(
      <MemoryRouter>
        <MemoryMonitor />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("restricted_team_note")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("restricted_team_note"));

    expect(screen.getByTestId("memory-details-panel")).toHaveTextContent(
      "[RESTRICTED_VALUE_HIDDEN]"
    );
  });
});
