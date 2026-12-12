export interface MaskedCustomer {
  id: number;
  customer_code: string;
  full_name: string;
  email: string;
  phone: string;
  dob: string;
  address: string;
  synthetic_aadhaar: string;
  synthetic_pan: string;
  kyc_status: string;
  risk_tier: string;
  is_synthetic: boolean;
}

export interface KYCSubgraphResult {
  customer_id: number;
  verified: boolean;
  high_risk: boolean;
  risk_level: "low" | "medium" | "high" | "critical";
  requires_human_review: boolean;
  kyc_status: string;
  risk_tier: string;
  watchlist_hit: boolean;
  aadhaar_valid: boolean;
  pan_valid: boolean;
  name_match: boolean;
  dob_match: boolean;
  masked_customer: Partial<MaskedCustomer>;
  reasons: string[];
  reason: string;
  explanation: string;
  shield_validated: boolean;
  audit_event_ids: number[];
  sub_thread_id?: string;
}

export interface FraudSubgraphResult {
  claim_id: number;
  fraud_alert: boolean;
  fraud_score: number;
  risk_level: "low" | "medium" | "high" | "critical";
  signals: string[];
  duplicate_bill_detected: boolean;
  repeated_claims_count: number;
  amount_outlier: boolean;
  alert_id: string | null;
  reasons: string[];
  explanation: string;
  shield_validated: boolean;
  audit_event_ids: number[];
  sub_thread_id?: string;
}

export interface AgentExecutionEvent {
  id: number;
  sequence_no: number;
  actor_type: string;
  actor_id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  decision: string;
  details: Record<string, unknown>;
  created_at: string;
}
