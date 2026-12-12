import { Bot, CheckCircle2, Lock, Shield, Workflow } from "lucide-react";
import type { Agent } from "../types/agent";

interface AgentCardProps {
  agent: Agent;
  isSelected: boolean;
  onInspect: (agent: Agent) => void;
  onSelect: (agent: Agent) => void;
}

export function AgentCard({
  agent,
  isSelected,
  onInspect,
  onSelect,
}: AgentCardProps) {
  const isDisabled = agent.status !== "active";

  return (
    <article
      data-testid={`agent-card-${agent.id}`}
      className={`flex flex-col justify-between rounded-xl border p-5 transition ${
        isSelected
          ? "border-emerald-500/70 bg-emerald-950/20"
          : isDisabled
            ? "border-slate-800/80 bg-slate-900/40 opacity-80"
            : "border-slate-800 bg-slate-900/80 hover:border-slate-700"
      }`}
    >
      <div>
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div
              className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${
                isDisabled
                  ? "bg-slate-800 text-slate-400"
                  : "bg-emerald-500/15 text-emerald-400"
              }`}
            >
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-slate-100">
                {agent.name}
              </h3>
              <p className="text-xs text-slate-400">
                Owner: <span className="text-slate-300">{agent.owner}</span> • v
                {agent.version}
              </p>
            </div>
          </div>

          <span
            className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${
              isDisabled
                ? "border border-rose-500/30 bg-rose-500/10 text-rose-300"
                : "border border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
            }`}
          >
            {agent.status}
          </span>
        </div>

        <p className="mt-3 text-xs leading-relaxed text-slate-300">
          {agent.description}
        </p>

        <div className="mt-4 flex items-center gap-2 text-xs text-slate-400">
          <Workflow className="h-3.5 w-3.5 text-indigo-400" />
          <span>Workflow:</span>
          <span className="rounded bg-indigo-500/15 px-2 py-0.5 font-medium text-indigo-300">
            {agent.workflow_type}
          </span>
        </div>

        <div className="mt-3">
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
            <Shield className="h-3 w-3 text-sky-400" />
            Permissions / Scopes
          </div>
          <div className="flex flex-wrap gap-1.5">
            {agent.scopes.map((scope) => (
              <span
                key={scope}
                className="rounded border border-slate-700/80 bg-slate-950/70 px-2 py-0.5 font-mono text-[11px] text-slate-300"
              >
                {scope}
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className="mt-5 flex items-center justify-between gap-2 border-t border-slate-800/80 pt-3">
        <button
          type="button"
          onClick={() => onInspect(agent)}
          className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
        >
          View Details
        </button>

        <button
          type="button"
          disabled={isDisabled}
          onClick={() => onSelect(agent)}
          aria-label={`Select ${agent.name}`}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
            isDisabled
              ? "cursor-not-allowed border border-slate-800 bg-slate-800/50 text-slate-500"
              : isSelected
                ? "bg-emerald-600 text-white"
                : "bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30"
          }`}
        >
          {isDisabled ? (
            <>
              <Lock className="h-3.5 w-3.5" />
              Disabled
            </>
          ) : (
            <>
              <CheckCircle2 className="h-3.5 w-3.5" />
              {isSelected ? "Selected" : "Select Agent"}
            </>
          )}
        </button>
      </div>
    </article>
  );
}
