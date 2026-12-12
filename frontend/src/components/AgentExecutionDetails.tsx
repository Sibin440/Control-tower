import { Activity, ArrowRight } from "lucide-react";
import type { AgentExecutionEvent } from "../types/workflows";

interface AgentExecutionDetailsProps {
  executions: AgentExecutionEvent[];
}

export function AgentExecutionDetails({
  executions,
}: AgentExecutionDetailsProps) {
  return (
    <section
      aria-label="Agent Execution History"
      data-testid="agent-execution-details"
      className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs"
    >
      <div className="mb-3 flex items-center gap-2">
        <Activity className="h-4 w-4 text-indigo-400" />
        <h3 className="text-sm font-semibold text-white">
          Controlled Agent Execution History ({executions.length})
        </h3>
      </div>

      {executions.length === 0 ? (
        <p className="text-slate-400">
          No inter-agent or subgraph executions recorded yet.
        </p>
      ) : (
        <div className="space-y-2">
          {executions.map((evt) => (
            <div
              key={evt.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-[10px] text-slate-500">
                  #{evt.sequence_no}
                </span>
                <span className="font-semibold text-slate-200">
                  {evt.actor_id}
                </span>
                <ArrowRight className="h-3 w-3 text-slate-500" />
                <span className="font-mono text-indigo-300">{evt.action}</span>
                <span className="text-slate-400">
                  ({evt.resource_type}: {evt.resource_id})
                </span>
              </div>

              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                  evt.decision === "ALLOW"
                    ? "bg-emerald-500/15 text-emerald-300"
                    : evt.decision === "NEEDS_APPROVAL"
                      ? "bg-amber-500/15 text-amber-300"
                      : "bg-rose-500/15 text-rose-300"
                }`}
              >
                {evt.decision}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
