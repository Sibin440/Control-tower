import {
  Activity,
  CheckCircle2,
  Database,
  GitBranch,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { useHealthStatus } from "../hooks/useHealthStatus";
import { getApiBaseUrl } from "../api/client";

export function HealthStatusCard() {
  const {
    health,
    graphResult,
    loading,
    graphLoading,
    error,
    refresh,
    verifyGraph,
  } = useHealthStatus();

  const isHealthy = health?.status === "healthy";

  return (
    <section
      aria-label="System Health Status"
      className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 shadow-lg"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-100">
              Backend &amp; Persistence Health
            </h2>
            <p className="text-xs text-slate-400">
              Target API: <code className="text-slate-300">{getApiBaseUrl()}</code>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void verifyGraph()}
            disabled={graphLoading || loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/40 bg-indigo-500/10 px-3 py-1.5 text-xs font-medium text-indigo-300 transition hover:bg-indigo-500/20 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <GitBranch className="h-3.5 w-3.5" />
            {graphLoading ? "Running Graph..." : "Verify LangGraph"}
          </button>
          <button
            type="button"
            onClick={() => void refresh()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            {loading ? "Checking..." : "Refresh"}
          </button>
        </div>
      </div>

      {loading && !health && (
        <div className="py-6 text-sm text-slate-400" role="status">
          Connecting to FastAPI health endpoint...
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-2.5 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200"
        >
          <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div>
            <p className="font-medium">Health Check Failed</p>
            <p className="text-xs text-rose-300">{error}</p>
          </div>
        </div>
      )}

      {health && (
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>API Status</span>
              {isHealthy ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              ) : (
                <XCircle className="h-4 w-4 text-amber-400" />
              )}
            </div>
            <p className="mt-1.5 text-sm font-semibold capitalize text-slate-100">
              {health.status}
            </p>
            <p className="mt-0.5 text-xs text-slate-400">
              {health.service} v{health.version} ({health.environment})
            </p>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>SQLite / SQLAlchemy</span>
              <Database className="h-4 w-4 text-sky-400" />
            </div>
            <p className="mt-1.5 text-sm font-semibold capitalize text-slate-100">
              {health.database}
            </p>
            <p className="mt-0.5 text-xs text-slate-400">Relational metadata store</p>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>LangGraph Checkpointer</span>
              <GitBranch className="h-4 w-4 text-indigo-400" />
            </div>
            <p className="mt-1.5 text-sm font-semibold capitalize text-slate-100">
              {health.checkpointer}
            </p>
            <p className="mt-0.5 text-xs text-slate-400">SQLite thread persistence</p>
          </div>
        </div>
      )}

      {graphResult && (
        <div className="mt-4 rounded-lg border border-indigo-500/30 bg-indigo-950/30 p-3.5 text-xs text-indigo-200">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-indigo-300">
              LangGraph Ping Verified (Thread: {graphResult.thread_id})
            </span>
            <span className="rounded bg-emerald-500/20 px-2 py-0.5 font-medium text-emerald-300">
              Persisted: {graphResult.persisted_status}
            </span>
          </div>
          <p className="mt-1 text-slate-300">
            Steps: {graphResult.steps.join(" → ")} | Message: {graphResult.message}
          </p>
        </div>
      )}
    </section>
  );
}
