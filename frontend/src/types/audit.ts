import type { ApprovalRecord, WorkflowTask } from "./claims";
import type { ApprovalHistoryItem } from "./approvals";

export interface AuditEvent {
  id: number;
  event_id: string | null;
  sequence_no: number;
  task_id: number | null;
  thread_id: string | null;
  agent_id: string | null;
  node_name: string | null;
  event_type: string;
  actor_type: string;
  actor_id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  decision: string;
  reason: string;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  details: Record<string, unknown>;
  prev_hash: string;
  record_hash: string;
  created_at: string;
}

export interface AuditVerificationResult {
  valid: boolean;
  records_checked: number;
  broken_sequence_no: number | null;
  tamper_type: string;
  failure_reason: string | null;
}

export interface WorkflowReplayResponse {
  thread_id: string;
  read_only_replay: boolean;
  reexecuted_side_effects: boolean;
  task: WorkflowTask;
  events: AuditEvent[];
  approvals: ApprovalRecord[];
  approval_history: ApprovalHistoryItem[];
  shield_alerts: Array<{
    id: number;
    event_type: string;
    alert_type: string;
    severity: string;
    quarantine_status: string;
    detection_reasons: string[];
    created_at: string;
  }>;
  payments: Array<{
    tx_reference: string;
    amount: number;
    currency: string;
    status: string;
    is_simulated: boolean;
  }>;
  final_outcome: {
    task_status: string;
    current_node: string | null;
    claim_status?: string | null;
  };
  chain_verification: AuditVerificationResult;
}
