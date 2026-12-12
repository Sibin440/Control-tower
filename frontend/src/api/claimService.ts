import { axiosClient } from "./axiosClient";
import type { ApprovalRecord, ClaimRecord, ClaimSubmitResponse, WorkflowTask } from "../types/claims";

export interface ClaimDetailBundle {
  claim: ClaimRecord;
  latest_task: WorkflowTask | null;
  approvals: ApprovalRecord[];
  payments: Array<{
    tx_reference: string;
    amount: number;
    currency: string;
    status: string;
    is_simulated: boolean;
  }>;
}

export const claimService = {
  async listClaims(limit = 50): Promise<ClaimRecord[]> {
    const response = await axiosClient.get<ClaimRecord[]>("/api/claims", {
      params: { limit },
    });
    return response.data;
  },

  async getClaimDetail(claimId: number): Promise<ClaimDetailBundle> {
    const response = await axiosClient.get<ClaimDetailBundle>(
      `/api/claims/${claimId}`
    );
    return response.data;
  },

  async submitSyntheticClaim(payload: {
    claim_id: number;
    officer_id: string;
    document_text?: string;
  }): Promise<ClaimSubmitResponse> {
    const response = await axiosClient.post<ClaimSubmitResponse>(
      "/api/claims/submit",
      payload
    );
    return response.data;
  },

  async submitPdfClaim(formData: FormData): Promise<ClaimSubmitResponse> {
    const response = await axiosClient.post<ClaimSubmitResponse>(
      "/api/claims/submit",
      formData,
      { headers: { "Content-Type": "multipart/form-data" } }
    );
    return response.data;
  },
};
