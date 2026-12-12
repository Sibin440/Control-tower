export type AgentStatus = "active" | "disabled";

export interface Agent {
  id: number;
  name: string;
  owner: string;
  description: string;
  version: string;
  status: AgentStatus;
  scopes: string[];
  workflow_type: string;
  workflow_id: string;
  selectable: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentListResponse {
  items: Agent[];
  total: number;
}

export interface AgentCreateInput {
  name: string;
  owner: string;
  description: string;
  version: string;
  scopes: string[];
  workflow_type: string;
  workflow_id: string;
  status?: AgentStatus;
}

export interface AgentFilterParams {
  q?: string;
  status?: string;
  owner?: string;
  workflow_type?: string;
  selectable_only?: boolean;
}

export interface AgentSelectResponse {
  selected: boolean;
  agent: Agent;
  message: string;
}

export interface SyntheticSummary {
  users: number;
  agents: number;
  customers: number;
  policies: number;
  claims: number;
  watchlist_records: number;
  is_synthetic_only: boolean;
}
