import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { agentService } from "../api/agentService";
import { AgentDirectory } from "../pages/AgentDirectory";
import type { Agent } from "../types/agent";

const mockAgents: Agent[] = [
  {
    id: 1,
    name: "Claims Agent",
    owner: "Claims Team",
    description: "Claim extraction, policy checks, fraud coordination, decision drafting.",
    version: "1.0.0",
    status: "active",
    scopes: ["claims:read", "policy:read", "fraud:check", "decision:draft", "payment:request"],
    workflow_type: "claims",
    workflow_id: "claims_workflow_v1",
    selectable: true,
    created_at: "2026-12-10T06:00:00Z",
    updated_at: "2026-12-10T06:00:00Z",
  },
  {
    id: 2,
    name: "KYC Agent",
    owner: "Onboarding Team",
    description: "Identity validation and document matching.",
    version: "1.0.0",
    status: "active",
    scopes: ["kyc:read:masked", "watchlist:read", "kyc:draft"],
    workflow_type: "kyc",
    workflow_id: "kyc_workflow_v1",
    selectable: true,
    created_at: "2026-12-10T06:00:00Z",
    updated_at: "2026-12-10T06:00:00Z",
  },
  {
    id: 3,
    name: "Fraud Check Agent",
    owner: "Fraud Team",
    description: "Duplicate bills, repeated claims, unusual claim amounts.",
    version: "1.0.0",
    status: "disabled",
    scopes: ["claims:read:summary", "alerts:create"],
    workflow_type: "fraud",
    workflow_id: "fraud_workflow_v1",
    selectable: false,
    created_at: "2026-12-10T06:00:00Z",
    updated_at: "2026-12-10T06:00:00Z",
  },
];

describe("AgentDirectory", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(agentService, "getSyntheticSummary").mockResolvedValue({
      users: 4,
      agents: 3,
      customers: 100,
      policies: 150,
      claims: 200,
      watchlist_records: 25,
      is_synthetic_only: true,
    });
  });

  it("displays all agents from API and prevents selecting disabled agents", async () => {
    vi.spyOn(agentService, "listAgents").mockResolvedValue({
      items: mockAgents,
      total: mockAgents.length,
    });

    render(
      <MemoryRouter>
        <AgentDirectory />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Claims Agent")).toBeInTheDocument();
    });

    expect(screen.getByText("KYC Agent")).toBeInTheDocument();
    expect(screen.getByText("Fraud Check Agent")).toBeInTheDocument();
    expect(screen.getByText("100")).toBeInTheDocument();
    expect(screen.getByText("200")).toBeInTheDocument();

    const disabledBtn = screen.getByRole("button", {
      name: /Select Fraud Check Agent/i,
    });
    expect(disabledBtn).toBeDisabled();

    const activeBtn = screen.getByRole("button", {
      name: /Select Claims Agent/i,
    });
    expect(activeBtn).toBeEnabled();
  });

  it("queries API on search and opens agent details view", async () => {
    const listSpy = vi
      .spyOn(agentService, "listAgents")
      .mockResolvedValue({ items: mockAgents, total: mockAgents.length });

    render(
      <MemoryRouter>
        <AgentDirectory />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("KYC Agent")).toBeInTheDocument();
    });

    const searchInput = screen.getByLabelText("Search agents");
    fireEvent.change(searchInput, { target: { value: "KYC" } });

    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith(
        expect.objectContaining({ q: "KYC" })
      );
    });

    const detailButtons = screen.getAllByRole("button", { name: /View Details/i });
    fireEvent.click(detailButtons[1]);

    expect(screen.getByTestId("agent-details-panel")).toHaveTextContent(
      "kyc_workflow_v1"
    );
  });
});
