import { apiClient } from "./client";
import type { WorkflowTask } from "../types/claims";
import type {
  AgentExecutionEvent,
  FraudSubgraphResult,
  KYCSubgraphResult,
  MaskedCustomer,
} from "../types/workflows";

export const workflowService = {
  async listMaskedCustomers(limit = 30): Promise<MaskedCustomer[]> {
    const response = await apiClient.get<MaskedCustomer[]>("/api/customers", {
      params: { limit },
    });
    return response.data;
  },

  async runKycValidation(payload: {
    customer_id: number;
    submitted_name?: string;
    submitted_dob?: string;
    submitted_aadhaar?: string;
    submitted_pan?: string;
    document_text?: string;
  }): Promise<{ task: WorkflowTask; kyc_result: KYCSubgraphResult }> {
    const response = await apiClient.post<{
      task: WorkflowTask;
      kyc_result: KYCSubgraphResult;
    }>("/api/kyc/validate", payload);
    return response.data;
  },

  async runFraudCheck(
    claimId: number
  ): Promise<{ task: WorkflowTask; fraud_result: FraudSubgraphResult }> {
    const response = await apiClient.post<{
      task: WorkflowTask;
      fraud_result: FraudSubgraphResult;
    }>("/api/fraud/check", { claim_id: claimId });
    return response.data;
  },

  async listAgentExecutions(limit = 30): Promise<AgentExecutionEvent[]> {
    const response = await apiClient.get<AgentExecutionEvent[]>(
      "/api/workflows/executions",
      { params: { limit } }
    );
    return response.data;
  },
};
