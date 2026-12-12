import type { ApprovalRecord, ClaimRecord, TaskResultData, WorkflowTask } from "./claims";

export interface OperatorProfile {
  id: number;
  username: string;
  full_name: string;
  role: string;
  team: string;
  can_approve: boolean;
  is_admin?: boolean;
}

export interface OperatorTokenResponse {
  token: string;
  username: string;
  full_name: string;
  role: string;
  team: string;
  can_approve: boolean;
  is_admin?: boolean;
}

export interface ApprovalHistoryItem {
  id: number;
  approval_id: number;
  task_id: number;
  thread_id: string;
  officer_id: string;
  officer_role: string;
  decision: string;
  reason: string;
  note: string | null;
  created_at: string;
}

export interface EnrichedApproval extends ApprovalRecord {
  officer_id?: string | null;
  claim_id?: number | null;
  claim_number?: string | null;
  task_status?: string | null;
  current_node?: string | null;
}

export interface ApprovalDetail {
  approval: EnrichedApproval;
  task: WorkflowTask;
  claim: ClaimRecord | null;
  risk_results: {
    shield_result?: TaskResultData["shield_result"];
    policy_result?: TaskResultData["policy_result"];
    kyc_result?: TaskResultData["kyc_result"];
    fraud_result?: TaskResultData["fraud_result"];
    extracted_claim_data?: TaskResultData["extracted_claim_data"];
    decision_draft?: TaskResultData["decision_draft"];
  };
  history: ApprovalHistoryItem[];
}
