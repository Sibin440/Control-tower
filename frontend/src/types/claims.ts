export interface ClaimRecord {
  id: number;
  claim_number: string;
  customer_id: number;
  policy_id: number;
  claim_type: string;
  incident_date: string;
  claimed_amount: number;
  approved_amount: number | null;
  description: string;
  invoice_number: string;
  provider_name: string;
  status: string;
  fraud_flag: boolean;
  fraud_score: number;
  is_duplicate: boolean;
  submitted_at: string;
}

export interface ClaimSubmitResponse {
  task_id: number;
  task_code: string;
  thread_id: string;
  claim_id: number | null;
  status: string;
  message: string;
}

export interface TaskResultData {
  extracted_claim_data?: {
    hospital?: string;
    bill_number?: string;
    amount?: number;
    date?: string;
    policy_id?: number | string;
    claim_details?: string;
    extraction_source?: string;
  } | null;
  policy_result?: {
    valid?: boolean;
    reason?: string;
    reason_code?: string;
    payable_amount?: number;
  } | null;
  kyc_result?: {
    verified?: boolean;
    high_risk?: boolean;
    kyc_status?: string;
    risk_tier?: string;
    reason?: string;
  } | null;
  fraud_result?: {
    fraud_alert?: boolean;
    fraud_score?: number;
    signals?: string[];
    alert_id?: string | null;
  } | null;
  shield_result?: {
    safe?: boolean;
    blocked?: boolean;
    risk_level?: string;
    findings?: string[];
    warnings?: string[];
  } | null;
  decision_draft?: {
    outcome?: string;
    payable_amount?: number;
    reasons?: string[];
  } | null;
  payment_request?: {
    decision?: string;
    amount?: number;
    reason?: string;
    tx_reference?: string;
    executed?: boolean;
    idempotent_replay?: boolean;
  } | null;
  approval_status?: string;
  claim_status?: string;
  errors?: string[];
  audit_event_ids?: number[];
}

export interface WorkflowTask {
  id: number;
  task_code: string;
  thread_id: string;
  workflow_type: string;
  agent_id: number | null;
  claim_id: number | null;
  customer_id: number | null;
  status: string;
  current_node: string | null;
  payload: Record<string, unknown>;
  result: TaskResultData | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface ApprovalRecord {
  id: number;
  task_id: number;
  thread_id: string;
  requested_by_agent_id: number | null;
  action_type: string;
  requested_amount: number | null;
  reason: string;
  status: string;
  reviewer_id: number | null;
  reviewer_note: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface ApprovalDecisionResponse {
  approval: ApprovalRecord;
  task: WorkflowTask;
  message: string;
}
