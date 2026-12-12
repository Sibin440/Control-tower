import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { taskService, type OverviewMetrics } from "../api/taskService";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import {
  HealthStatusCard,
  OverviewMetricsGrid,
} from "../components/dashboard";

export function OverviewPage() {
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadMetrics = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await taskService.getOverview();
      setMetrics(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load Control Tower metrics"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadMetrics();
  }, []);

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">
            Control Tower Overview
          </h2>
          <p className="text-xs text-slate-400">
            Real-time governance telemetry across Banking &amp; Loan Approvals, KYC,
            Fraud, Human Review, and Security Shield
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadMetrics()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Metrics
        </button>
      </div>

      {error && <ErrorBanner message={error} />}

      {loading && !metrics ? (
        <LoadingSkeleton rows={4} />
      ) : (
        metrics && <OverviewMetricsGrid metrics={metrics} />
      )}

      <HealthStatusCard />
    </div>
  );
}
