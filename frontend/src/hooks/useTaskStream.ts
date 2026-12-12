import { useCallback, useEffect, useState } from "react";
import { getApiBaseUrl } from "../api/axiosClient";
import { taskService } from "../api/taskService";

export interface LiveTaskItem {
  id: number;
  task_code: string;
  thread_id: string;
  workflow_type: string;
  agent_id: number | null;
  claim_id: number | null;
  status: string;
  current_node: string | null;
  updated_at: string | null;
}

export function useTaskStream() {
  const [tasks, setTasks] = useState<LiveTaskItem[]>([]);
  const [connected, setConnected] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const refreshFallback = useCallback(async () => {
    setLoading(true);
    try {
      const rows = await taskService.listTasks();
      setTasks(
        rows.map((t) => ({
          id: t.id,
          task_code: t.task_code,
          thread_id: t.thread_id,
          workflow_type: t.workflow_type,
          agent_id: t.agent_id,
          claim_id: t.claim_id,
          status: t.status,
          current_node: t.current_node,
          updated_at: t.updated_at,
        }))
      );
      setLastUpdated(new Date().toISOString());
      setError(null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load task activity"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshFallback();

    if (typeof EventSource === "undefined") {
      return;
    }

    const streamUrl = `${getApiBaseUrl()}/api/tasks/stream`;
    const es = new EventSource(streamUrl);

    es.onopen = () => {
      setConnected(true);
      setError(null);
    };

    es.addEventListener("task_update", (event) => {
      try {
        const parsed = JSON.parse((event as MessageEvent).data) as {
          tasks?: LiveTaskItem[];
        };
        if (Array.isArray(parsed.tasks)) {
          setTasks(parsed.tasks);
          setLastUpdated(new Date().toISOString());
          setLoading(false);
        }
      } catch {
        // Ignore malformed SSE frame
      }
    });

    es.onerror = () => {
      setConnected(false);
    };

    return () => {
      es.close();
    };
  }, [refreshFallback]);

  return {
    tasks,
    connected,
    loading,
    error,
    lastUpdated,
    refreshFallback,
  };
}
