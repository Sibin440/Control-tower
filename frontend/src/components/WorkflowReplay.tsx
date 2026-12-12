import { PlayCircle, ShieldCheck } from "lucide-react";
import type { WorkflowReplayResponse } from "../types/audit";
import type { WorkflowTask } from "../types/claims";

interface WorkflowReplayProps {
  tasks: WorkflowTask[];
  selectedThreadId: string;
  replay: WorkflowReplayResponse | null;
  loading: boolean;
  onSelectThread: (threadId: string) => void;
  onReplay: (threadId: string) => void;
}

export function WorkflowReplay({
  tasks,
  selectedThreadId,
  replay,
  loading,
  onSelectThread,
  onReplay,
}: WorkflowReplayProps) {
  return (
    <section
      aria-label="Read-Only Workflow Replay"
      data-testid="workflow-replay-panel"
      className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
            <PlayCircle className="h-4 w-4 text-sky-400" />
            Read-Only Black Box Replay (Zero Side Effects)
          </h3>
          <p className="mt-0.5 text-slate-400">
            Reconstructs full execution timeline, Checkpoint decisions, approvals,
            and Shield alerts without re-executing payments or tools.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select workflow thread for replay"
            value={selectedThreadId}
            onChange={(e) => onSelectThread(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
          >
            {tasks.map((t) => (
              <option key={t.thread_id} value={t.thread_id}>
                {t.task_code} — {t.thread_id} ({t.status})
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={loading || !selectedThreadId}
            onClick={() => onReplay(selectedThreadId)}
            className="rounded-lg bg-sky-500 px-3.5 py-1.5 font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            {loading ? "Replaying..." : "Replay Thread"}
          </button>
        </div>
      </div>

      {replay && (
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <p className="text-slate-400">Final Outcome</p>
            <p className="mt-1 font-semibold text-white">
              {replay.final_outcome.task_status} (
              {replay.final_outcome.claim_status ?? "n/a"})
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <p className="text-slate-400">Recorded Events</p>
            <p className="mt-1 font-semibold text-indigo-300">
              {replay.events.length} events
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <p className="text-slate-400">Approvals / Shield Alerts</p>
            <p className="mt-1 font-semibold text-amber-300">
              {replay.approval_history.length} approval events /{" "}
              {replay.shield_alerts.length} alerts
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <p className="text-slate-400">Simulated Payments</p>
            <p className="mt-1 flex items-center gap-1 font-semibold text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" />
              {replay.payments.length} tx (re-executed:{" "}
              {String(replay.reexecuted_side_effects)})
            </p>
          </div>
        </div>
      )}
    </section>
  );
}
