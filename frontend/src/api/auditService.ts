import { apiClient } from "./client";
import type {
  AuditEvent,
  AuditVerificationResult,
  WorkflowReplayResponse,
} from "../types/audit";

export const auditService = {
  async listEvents(params: {
    thread_id?: string;
    event_type?: string;
    decision?: string;
    limit?: number;
  } = {}): Promise<AuditEvent[]> {
    const response = await apiClient.get<AuditEvent[]>("/api/audit/events", {
      params,
    });
    return response.data;
  },

  async verifyChain(): Promise<AuditVerificationResult> {
    const response = await apiClient.get<AuditVerificationResult>(
      "/api/audit/verify"
    );
    return response.data;
  },

  async replayThread(threadId: string): Promise<WorkflowReplayResponse> {
    const response = await apiClient.get<WorkflowReplayResponse>(
      `/api/audit/replay/${encodeURIComponent(threadId)}`
    );
    return response.data;
  },
};
