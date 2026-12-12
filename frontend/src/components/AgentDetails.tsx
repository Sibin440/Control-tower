import {
  Ban,
  Bot,
  CheckCircle2,
  Lock,
  Power,
  Shield,
  Workflow,
  X,
} from "lucide-react";
import type { Agent } from "../types/agent";

interface AgentDetailsProps {
  agent: Agent | null;
  isSelected: boolean;
  actionLoading: boolean;
  onClose: () => void;
  onSelect: (agent: Agent) => void;
  onToggleStatus: (agent: Agent) => void;
}

export function AgentDetails({
  agent,
  isSelected,
  actionLoading,
  onClose,
  onSelect,
  onToggleStatus,
}: AgentDetailsProps) {
  if (!agent) {
    return (
      <aside
        aria-label="Agent Details"
        className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-400"
      >
        Select an agent card or table row to inspect its governance profile,
        permissions, and LangGraph workflow association.
      </aside>
    );
  }

  const isDisabled = agent.status !== "active";

  return (
    <aside
      aria-label="Agent Details"
      data-testid="agent-details-panel"
      className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl"
    >
      <div className="flex items-start justify-between gap-3 border-b border-slate-800 pb-4">
        <div className="flex items-center gap-3">
          <div
            className={`flex h-11 w-11 items-center justify-center rounded-lg ${
              isDisabled
                ? "bg-slate-800 text-slate-400"
                : "bg-emerald-500/15 text-emerald-400"
            }`}
          >
            <Bot className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-white">{agent.name}</h2>
            <p className="text-xs text-slate-400">
              {agent.owner} • Version {agent.version}
            </p>
          </div>
        </div>

        <button
          type="button"
          aria-label="Close agent details"
          onClick={onClose}
          className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="mt-4 space-y-4 text-xs">
        <div>
          <p className="font-semibold uppercase tracking-wider text-slate-400">
            Purpose &amp; Description
          </p>
          <p className="mt-1 leading-relaxed text-slate-200">
            {agent.description}
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <div>
            <p className="text-[11px] text-slate-400">Status</p>
            <p
              className={`mt-0.5 font-semibold uppercase ${
                isDisabled ? "text-rose-300" : "text-emerald-300"
              }`}
            >
              {agent.status}
            </p>
          </div>
          <div>
            <p className="text-[11px] text-slate-400">Workflow Type</p>
            <p className="mt-0.5 font-semibold text-indigo-300">
              {agent.workflow_type}
            </p>
          </div>
          <div className="col-span-2">
            <p className="flex items-center gap-1 text-[11px] text-slate-400">
              <Workflow className="h-3 w-3 text-indigo-400" />
              LangGraph Workflow Identifier
            </p>
            <p className="mt-0.5 font-mono text-slate-200">{agent.workflow_id}</p>
          </div>
        </div>

        <div>
          <p className="mb-2 flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
            <Shield className="h-3.5 w-3.5 text-sky-400" />
            Minimum Required Scopes ({agent.scopes.length})
          </p>
          <div className="flex flex-wrap gap-1.5">
            {agent.scopes.map((scope) => (
              <span
                key={scope}
                className="rounded border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 font-mono text-[11px] text-sky-200"
              >
                {scope}
              </span>
            ))}
          </div>
        </div>

        <div className="flex flex-col gap-2 border-t border-slate-800 pt-4 sm:flex-row">
          <button
            type="button"
            disabled={isDisabled || actionLoading}
            onClick={() => onSelect(agent)}
            className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-2 font-medium transition ${
              isDisabled
                ? "cursor-not-allowed bg-slate-800 text-slate-500"
                : isSelected
                  ? "bg-emerald-600 text-white"
                  : "bg-emerald-500 text-slate-950 hover:bg-emerald-400"
            }`}
          >
            {isDisabled ? (
              <>
                <Lock className="h-3.5 w-3.5" />
                Cannot Select Disabled Agent
              </>
            ) : (
              <>
                <CheckCircle2 className="h-3.5 w-3.5" />
                {isSelected ? "Selected for Run" : "Select Agent"}
              </>
            )}
          </button>

          <button
            type="button"
            disabled={actionLoading}
            onClick={() => onToggleStatus(agent)}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg border px-3 py-2 font-medium transition disabled:opacity-50 ${
              isDisabled
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
                : "border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20"
            }`}
          >
            {isDisabled ? (
              <>
                <Power className="h-3.5 w-3.5" />
                Enable Agent
              </>
            ) : (
              <>
                <Ban className="h-3.5 w-3.5" />
                Disable Agent
              </>
            )}
          </button>
        </div>
      </div>
    </aside>
  );
}
