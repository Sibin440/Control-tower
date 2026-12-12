export interface SecurityEvent {
  id: number;
  event_type: string;
  alert_type: string;
  severity: string;
  task_id: number | null;
  claim_id: number | null;
  source_name: string;
  document_status: string;
  quarantine_status: string;
  detection_reasons: string[];
  masked_summary: string | null;
  blocked: boolean;
  created_at: string;
}

export interface ShieldScanResponse {
  safe: boolean;
  blocked: boolean;
  risk_level: string;
  alert_type: string;
  findings: string[];
  warnings: string[];
  pii_masked_fields: string[];
  invisible_unicode_found: string[];
  hidden_white_text_found: boolean;
  quarantined: boolean;
  sanitized_preview: string;
}
