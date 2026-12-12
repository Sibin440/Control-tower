export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  environment: string;
  database: string;
  checkpointer: string;
  timestamp: string;
}

export interface GraphHealthResult {
  thread_id: string;
  executed_status: string;
  persisted_status: string;
  steps: string[];
  message: string;
}
