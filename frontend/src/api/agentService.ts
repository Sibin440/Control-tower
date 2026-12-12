import { apiClient } from "./client";
import type {
  Agent,
  AgentCreateInput,
  AgentFilterParams,
  AgentListResponse,
  AgentSelectResponse,
  SyntheticSummary,
} from "../types/agent";

export const agentService = {
  async listAgents(params: AgentFilterParams = {}): Promise<AgentListResponse> {
    const cleanParams: Record<string, string | boolean> = {};
    if (params.q && params.q.trim()) cleanParams.q = params.q.trim();
    if (params.status && params.status !== "all") cleanParams.status = params.status;
    if (params.owner && params.owner !== "all") cleanParams.owner = params.owner;
    if (params.workflow_type && params.workflow_type !== "all") {
      cleanParams.workflow_type = params.workflow_type;
    }
    if (params.selectable_only) cleanParams.selectable_only = true;

    const response = await apiClient.get<AgentListResponse>("/api/agents", {
      params: cleanParams,
    });
    return response.data;
  },

  async getAgent(agentId: number): Promise<Agent> {
    const response = await apiClient.get<Agent>(`/api/agents/${agentId}`);
    return response.data;
  },

  async registerAgent(payload: AgentCreateInput): Promise<Agent> {
    const response = await apiClient.post<Agent>("/api/agents", payload);
    return response.data;
  },

  async disableAgent(agentId: number): Promise<Agent> {
    const response = await apiClient.patch<Agent>(`/api/agents/${agentId}/disable`);
    return response.data;
  },

  async enableAgent(agentId: number): Promise<Agent> {
    const response = await apiClient.patch<Agent>(`/api/agents/${agentId}/enable`);
    return response.data;
  },

  async selectAgent(agentId: number): Promise<AgentSelectResponse> {
    const response = await apiClient.post<AgentSelectResponse>(
      `/api/agents/${agentId}/select`
    );
    return response.data;
  },

  async getSyntheticSummary(): Promise<SyntheticSummary> {
    const response = await apiClient.get<SyntheticSummary>("/api/synthetic/summary");
    return response.data;
  },
};
