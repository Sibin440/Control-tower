import { Activity, Radio, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { TaskStatus } from "../components/claims";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { useTaskStream } from "../hooks/useTaskStream";

export function ActivityMonitorPage() {
  const { tasks, connected, loading, error, lastUpdated, refreshFallback } =
    useTaskStream();

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <Activity className="h-5 w-5 text-emerald-400" />
            Live Activity Monitor (SSE)
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Real-time LangGraph thread execution, active node stage, and status
            updates streamed via Server-Sent Events
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <span
            data-testid="sse-status-badge"
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
              connected
                ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                : "border-amber-500/40 bg-amber-500/15 text-amber-300"
            }`}
          >
            <Radio className="h-3.5 w-3.5" />
            {connected ? "SSE Live Connected" : "SSE Standby / Snapshot"}
          </span>

          <button
            type="button"
            onClick={() => void refreshFallback()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Sync Now
          </button>
        </div>
      </div>

      {lastUpdated && (
        <p className="text-[11px] text-slate-500">
          Last stream update: {new Date(lastUpdated).toLocaleTimeString()}
        </p>
      )}

      {error && <ErrorBanner message={error} />}

      {loading && tasks.length === 0 ? (
        <LoadingSkeleton rows={4} />
      ) : tasks.length === 0 ? (
        <EmptyState
          title="No Workflow Activity Yet"
          description="Submit a claim, KYC check, or Fraud screening task to watch live graph transitions here."
        />
      ) : (
        <div
          data-testid="activity-monitor-table"
          className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/80"
        >
          <table className="min-w-full divide-y divide-slate-800 text-left text-xs">
            <thead className="bg-slate-900 text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3">Task Code</th>
                <th className="px-4 py-3">Workflow</th>
                <th className="px-4 py-3">Agent ID</th>
                <th className="px-4 py-3">Thread ID</th>
                <th className="px-4 py-3">Stage &amp; Status</th>
                <th className="px-4 py-3 text-right">Claim</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {tasks.map((t) => (
                <tr key={t.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-semibold text-white">
                    {t.task_code}
                  </td>
                  <td className="px-4 py-3 uppercase text-indigo-300">
                    {t.workflow_type}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-300">
                    {t.agent_id ? `agent:${t.agent_id}` : "system"}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-400">
                    {t.thread_id}
                  </td>
                  <td className="px-4 py-3">
                    <TaskStatus status={t.status} currentNode={t.current_node} />
                  </td>
                  <td className="px-4 py-3 text-right">
                    {t.claim_id ? (
                      <Link
                        to={`/claims/${t.claim_id}`}
                        className="text-emerald-400 hover:underline"
                      >
                        Claim #{t.claim_id}
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
