import { axiosClient } from "./axiosClient";
import type { WorkflowTask } from "../types/claims";

export interface OverviewMetrics {
  total_claims: number;
  claim_tasks?: number;
  total_loans?: number;
  approved_loans?: number;
  rejected_loans?: number;
  pending_loans?: number;
  running_tasks: number;
  waiting_tasks: number;
  completed_tasks: number;
  pending_approvals: number;
  security_alerts: number;
  active_agents: number;
  total_agents: number;
  audit_chain_valid: boolean;
}

export const taskService = {
  async listTasks(workflowType?: string): Promise<WorkflowTask[]> {
    const response = await axiosClient.get<WorkflowTask[]>("/api/tasks", {
      params: workflowType ? { workflow_type: workflowType } : {},
    });
    return response.data;
  },

  async getTask(taskId: number): Promise<WorkflowTask> {
    const response = await axiosClient.get<WorkflowTask>(`/api/tasks/${taskId}`);
    return response.data;
  },

  async getOverview(): Promise<OverviewMetrics> {
    const response = await axiosClient.get<OverviewMetrics>("/api/overview");
    return response.data;
  },
};
