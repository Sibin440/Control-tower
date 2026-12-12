import { useCallback, useEffect, useState } from "react";
import { fetchHealthStatus, runGraphHealthCheck } from "../api/healthApi";
import type { GraphHealthResult, HealthStatus } from "../types/health";

interface UseHealthStatusResult {
  health: HealthStatus | null;
  graphResult: GraphHealthResult | null;
  loading: boolean;
  graphLoading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  verifyGraph: () => Promise<void>;
}

export function useHealthStatus(): UseHealthStatusResult {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [graphResult, setGraphResult] = useState<GraphHealthResult | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [graphLoading, setGraphLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchHealthStatus();
      setHealth(data);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to reach ClaimGuard backend";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  const verifyGraph = useCallback(async () => {
    setGraphLoading(true);
    setError(null);
    try {
      const result = await runGraphHealthCheck();
      setGraphResult(result);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to verify LangGraph execution";
      setError(message);
    } finally {
      setGraphLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return {
    health,
    graphResult,
    loading,
    graphLoading,
    error,
    refresh,
    verifyGraph,
  };
}
