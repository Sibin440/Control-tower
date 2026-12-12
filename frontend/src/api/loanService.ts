import { axiosClient, getApiBaseUrl } from "./axiosClient";

export interface LoanApplyPayload {
  applicant_name: string;
  applicant_email: string;
  applicant_phone: string;
  pan_number: string;
  aadhaar_number: string;
  employment_type: string;
  monthly_income: number;
  existing_emi: number;
  bank_branch: string;
  loan_type: string;
  requested_amount: number;
  tenure_months: number;
  purpose: string;
  submitted_documents: string[];
  document_text?: string;
  officer_id?: string;
  workflow_mode?: string;
  applicant_username?: string;
}

export interface VerificationDocumentEntry {
  doc_type: string;
  filename?: string | null;
  uploaded: boolean;
  ocr_engine: string;
  confidence: number;
  match_status: "matched" | "mismatch" | "missing" | string;
  extracted_fields?: {
    applicant_name?: string | null;
    masked_pan?: string | null;
    masked_aadhaar?: string | null;
    monthly_income?: number | null;
    bank_name?: string | null;
  };
  findings: string[];
}

export interface EligibilityRuleCheck {
  rule: string;
  policy_limit: string;
  actual_value: string;
  passed: boolean;
  category: string;
}

export interface VerificationReport {
  overall_status: "matched" | "issues_detected" | string;
  all_requirements_met: boolean;
  recommended_agent_action: "approve" | "reject_and_escalate" | string;
  ocr_engines: string[];
  documents: VerificationDocumentEntry[];
  mismatches: string[];
  missing_information: string[];
  policy_violations: string[];
  eligibility_checks: EligibilityRuleCheck[];
  eligibility_recommendation?: string;
  summary: string;
}

export interface LoanApplication {
  id: number;
  application_number: string;
  customer_id: number | null;
  applicant_name: string;
  applicant_email: string;
  applicant_phone: string;
  masked_pan: string;
  masked_aadhaar: string;
  employment_type: string;
  monthly_income: number;
  existing_emi: number;
  bank_branch: string;
  loan_type: string;
  requested_amount: number;
  tenure_months: number;
  purpose: string;
  submitted_documents: string[];
  document_files?: Array<{
    doc_type: string;
    filename: string;
    mime_type: string;
    size_bytes: number;
  }> | null;
  workflow_mode?: string;
  applicant_username?: string | null;
  proposed_emi: number;
  dti_ratio: number;
  status: string;
  document_verification_result?: {
    verified?: boolean;
    blocked?: boolean;
    detected_documents?: string[];
    missing_documents?: string[];
    mismatches?: string[];
    missing_information?: string[];
    ocr_engines?: string[];
    shield_findings?: string[];
  } | null;
  kyc_result?: {
    verified?: boolean;
    high_risk?: boolean;
    pan_valid?: boolean;
    aadhaar_valid?: boolean;
    name_match?: boolean;
    watchlist_hit?: boolean;
    masked_pan?: string;
    masked_aadhaar?: string;
    reasons?: string[];
  } | null;
  financial_result?: {
    monthly_income?: number;
    existing_emi?: number;
    proposed_emi?: number;
    total_monthly_obligations?: number;
    dti_percent?: number;
    net_disposable_income?: number;
    repayment_capacity?: string;
  } | null;
  eligibility_result?: {
    eligible?: boolean;
    recommendation?: string;
    reasons?: string[];
  } | null;
  fraud_result?: {
    fraud_alert?: boolean;
    fraud_score?: number;
    signals?: string[];
    reasons?: string[];
  } | null;
  decision_result?: {
    route?: string;
    sanctioned?: boolean;
    sanction_reference?: string;
    final_status?: string;
    escalated_to_manager?: boolean;
    manager_override?: boolean;
    approved_by?: string;
    rejected_by?: string;
    reasons?: string[];
    decision_history?: DecisionHistoryEntry[];
    rejection_attribution?: RejectionAttribution | null;
  } | null;
  decision_history?: DecisionHistoryEntry[];
  rejection_attribution?: RejectionAttribution | null;
  verification_report?: VerificationReport | null;
  agent_decision?: string | null;
  agent_reviewer?: string | null;
  agent_notes?: string | null;
  agent_decided_at?: string | null;
  manager_decision?: string | null;
  manager_reviewer?: string | null;
  manager_notes?: string | null;
  manager_decided_at?: string | null;
  task_id: number | null;
  thread_id: string | null;
  created_by: string;
  created_at: string;
  updated_at?: string | null;
}

export interface DecisionHistoryEntry {
  step: number;
  timestamp: string;
  agent_id: string;
  agent_name: string;
  role?: string;
  stage: string;
  outcome: string;
  reason: string;
  failed_conditions: string[];
  remarks: string;
}

export interface RejectionAttribution {
  is_rejected_or_flagged: boolean;
  severity: "rejected" | "quarantined" | "escalated" | "flagged" | string;
  responsible_agent_id: string;
  responsible_agent_name: string;
  stage: string;
  rejection_reason: string;
  failed_validation_conditions: string[];
  remarks: string;
  flagging_agents?: Array<{
    agent_id: string;
    agent_name: string;
    outcome: string;
    reason: string;
    failed_conditions: string[];
  }>;
}

export interface LoanSubmitResponse {
  application_id: number;
  application_number: string;
  task_id: number;
  task_code: string;
  thread_id: string;
  status: string;
  workflow_mode?: string;
  message: string;
}

export interface LoanReportResponse {
  application: LoanApplication;
  verification_report: VerificationReport | null;
  audit_trail: Array<{
    event_id: string;
    sequence_no: number;
    actor_id: string;
    action: string;
    decision: string;
    reason: string;
    created_at: string | null;
  }>;
}

export interface LoanExtractAndValidateResponse {
  extracted_fields: {
    applicant_name?: string | null;
    pan_number?: string | null;
    aadhaar_number?: string | null;
    monthly_income?: number | null;
    bank_branch?: string | null;
    document_summary?: string;
  };
  detected_documents: string[];
  per_document: Array<{
    doc_type: string;
    filename: string;
    ocr_engine: string;
    confidence: number;
    valid: boolean;
    extracted_fields: {
      applicant_name?: string | null;
      pan_number?: string | null;
      aadhaar_number?: string | null;
      monthly_income?: number | null;
      bank_name?: string | null;
    };
    issues: string[];
  }>;
  validation: {
    valid_for_submission: boolean;
    missing_information: string[];
    mismatches: string[];
    invalid_documents: string[];
    policy_warnings: string[];
    policy_checks: Array<{
      rule: string;
      policy_limit: string;
      actual_value: string;
      passed: boolean;
    }>;
    proposed_emi: number;
    dti_percent: number;
  };
}

export const loanService = {
  async listApplications(params?: {
    status?: string;
    workflow_mode?: string;
    applicant_username?: string;
  }): Promise<LoanApplication[]> {
    const { data } = await axiosClient.get<LoanApplication[]>("/api/loans", {
      params,
    });
    return data;
  },

  async getApplication(applicationId: number): Promise<LoanApplication> {
    const { data } = await axiosClient.get<LoanApplication>(
      `/api/loans/${applicationId}`
    );
    return data;
  },

  async getVerificationReport(applicationId: number): Promise<LoanReportResponse> {
    const { data } = await axiosClient.get<LoanReportResponse>(
      `/api/loans/${applicationId}/report`
    );
    return data;
  },

  async applyJson(payload: LoanApplyPayload): Promise<LoanSubmitResponse> {
    const { data } = await axiosClient.post<LoanSubmitResponse>(
      "/api/loans/apply",
      payload
    );
    return data;
  },

  async applyWithPdf(formData: FormData): Promise<LoanSubmitResponse> {
    const { data } = await axiosClient.post<LoanSubmitResponse>(
      "/api/loans/apply",
      formData,
      { headers: { "Content-Type": "multipart/form-data" } }
    );
    return data;
  },

  async extractAndValidate(
    formData: FormData
  ): Promise<LoanExtractAndValidateResponse> {
    const { data } = await axiosClient.post<LoanExtractAndValidateResponse>(
      "/api/loans/extract-and-validate",
      formData,
      { headers: { "Content-Type": "multipart/form-data" } }
    );
    return data;
  },

  async submitAgentDecision(
    applicationId: number,
    decision: "approved" | "reject_and_escalate",
    note: string
  ): Promise<LoanApplication> {
    const { data } = await axiosClient.post<LoanApplication>(
      `/api/loans/${applicationId}/agent-decision`,
      { decision, note }
    );
    return data;
  },

  async submitManagerDecision(
    applicationId: number,
    decision: "approved" | "rejected",
    note: string
  ): Promise<LoanApplication> {
    const { data } = await axiosClient.post<LoanApplication>(
      `/api/loans/${applicationId}/manager-decision`,
      { decision, note }
    );
    return data;
  },

  getLoanStreamUrl(applicantUsername?: string): string {
    const base = `${getApiBaseUrl()}/api/loans/stream`;
    return applicantUsername
      ? `${base}?applicant_username=${encodeURIComponent(applicantUsername)}`
      : base;
  },
};
