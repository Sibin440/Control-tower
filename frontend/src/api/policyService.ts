import { axiosClient } from "./axiosClient";

export interface PolicyConfig {
  version: string;
  agent_permissions: Record<
    string,
    {
      allowed_workflows: string[];
      allowed_tools: string[];
      denied_tools: string[];
    }
  >;
  claim_access_rules: Record<string, unknown>;
  kyc_masking_rules: Record<string, unknown>;
  fraud_access_rules: Record<string, unknown>;
  payment_limits: {
    currency: string;
    allowed_agents: string[];
    auto_approve_max_amount: number;
    hard_max_amount: number;
  };
  human_approval_requirements: {
    payment_above_amount: number;
    require_approval_when_fraud_flagged: boolean;
    tools_requiring_conditional_approval: string[];
  };
}

export const policyService = {
  async getPolicy(): Promise<PolicyConfig> {
    const response = await axiosClient.get<PolicyConfig>("/api/checkpoint/policy");
    return response.data;
  },

  async updatePolicy(payload: {
    auto_approve_max_amount: number;
    hard_max_amount: number;
    payment_above_amount: number;
  }): Promise<PolicyConfig> {
    const response = await axiosClient.put<PolicyConfig>(
      "/api/checkpoint/policy",
      payload
    );
    return response.data;
  },
};
