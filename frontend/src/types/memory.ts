export interface MemoryRecord {
  id: number;
  memory_id: string;
  namespace: string;
  team: string;
  owner_id: string;
  agent_id: number | null;
  key: string;
  value: Record<string, unknown>;
  sensitivity: string;
  source_task_id: number | null;
  is_expired: boolean;
  expires_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface MemoryAccessEvent {
  id: number;
  sequence_no: number;
  actor_id: string;
  action: string;
  resource_id: string;
  decision: string;
  details: Record<string, unknown>;
  created_at: string;
}
