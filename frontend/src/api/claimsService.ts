import { apiClient } from "./client";
import type {
  ApprovalDecisionResponse,
  ApprovalRecord,
  ClaimRecord,
  ClaimSubmitResponse,
  WorkflowTask,
} from "../types/claims";

export const claimsService = {
  async listClaims(limit = 50): Promise<ClaimRecord[]> {
    const response = await apiClient.get<ClaimRecord[]>("/api/claims", {
      params: { limit },
    });
    return response.data;
  },

  async submitSyntheticClaim(payload: {
    claim_id: number;
    officer_id: string;
    document_text?: string;
  }): Promise<ClaimSubmitResponse> {
    const response = await apiClient.post<ClaimSubmitResponse>(
      "/api/claims/submit",
      payload
    );
    return response.data;
  },

  async submitPdfClaim(formData: FormData): Promise<ClaimSubmitResponse> {
    const response = await apiClient.post<ClaimSubmitResponse>(
      "/api/claims/submit",
      formData,
      {
        headers: {
          "Content-Type": "multipart/form-data",
        },
      }
    );
    return response.data;
  },

  async listTasks(workflowType?: string): Promise<WorkflowTask[]> {
    const response = await apiClient.get<WorkflowTask[]>("/api/tasks", {
      params: workflowType ? { workflow_type: workflowType } : {},
    });
    return response.data;
  },

  async getTask(taskId: number): Promise<WorkflowTask> {
    const response = await apiClient.get<WorkflowTask>(`/api/tasks/${taskId}`);
    return response.data;
  },

  async listApprovals(status?: string): Promise<ApprovalRecord[]> {
    const response = await apiClient.get<ApprovalRecord[]>("/api/approvals", {
      params: status ? { status } : {},
    });
    return response.data;
  },

  async approveTask(
    approvalId: number,
    note = ""
  ): Promise<ApprovalDecisionResponse> {
    const response = await apiClient.post<ApprovalDecisionResponse>(
      `/api/approvals/${approvalId}/approve`,
      { reviewer_username: "control.admin", note }
    );
    return response.data;
  },

  async rejectTask(
    approvalId: number,
    note = ""
  ): Promise<ApprovalDecisionResponse> {
    const response = await apiClient.post<ApprovalDecisionResponse>(
      `/api/approvals/${approvalId}/reject`,
      { reviewer_username: "control.admin", note }
    );
    return response.data;
  },
};
