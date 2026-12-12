import { apiClient, setAuthToken } from "./client";
import type { ApprovalDecisionResponse } from "../types/claims";
import type {
  ApprovalDetail,
  EnrichedApproval,
  OperatorProfile,
  OperatorTokenResponse,
} from "../types/approvals";

export const approvalService = {
  async listOperators(): Promise<OperatorProfile[]> {
    const response = await apiClient.get<OperatorProfile[]>("/api/auth/operators");
    return response.data;
  },

  async authenticateOperator(username: string): Promise<OperatorTokenResponse> {
    const response = await apiClient.post<OperatorTokenResponse>(
      "/api/auth/operator-token",
      { username }
    );
    setAuthToken(response.data.token);
    return response.data;
  },

  async listApprovals(status?: string): Promise<EnrichedApproval[]> {
    const response = await apiClient.get<EnrichedApproval[]>("/api/approvals", {
      params: status && status !== "all" ? { status } : {},
    });
    return response.data;
  },

  async getApprovalDetail(approvalId: number): Promise<ApprovalDetail> {
    const response = await apiClient.get<ApprovalDetail>(
      `/api/approvals/${approvalId}`
    );
    return response.data;
  },

  async approve(
    approvalId: number,
    payload: { reviewer_username?: string; note: string }
  ): Promise<ApprovalDecisionResponse> {
    const response = await apiClient.post<ApprovalDecisionResponse>(
      `/api/approvals/${approvalId}/approve`,
      payload
    );
    return response.data;
  },

  async reject(
    approvalId: number,
    payload: { reviewer_username?: string; note: string }
  ): Promise<ApprovalDecisionResponse> {
    const response = await apiClient.post<ApprovalDecisionResponse>(
      `/api/approvals/${approvalId}/reject`,
      payload
    );
    return response.data;
  },

  async cancel(
    approvalId: number,
    payload: { reviewer_username?: string; note: string }
  ): Promise<ApprovalDecisionResponse> {
    const response = await apiClient.post<ApprovalDecisionResponse>(
      `/api/approvals/${approvalId}/cancel`,
      payload
    );
    return response.data;
  },
};
