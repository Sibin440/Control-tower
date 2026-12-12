import { CheckCircle2, Eye, Lock } from "lucide-react";
import type { Agent } from "../types/agent";

interface AgentTableProps {
  agents: Agent[];
  selectedAgentId: number | null;
  onInspect: (agent: Agent) => void;
  onSelect: (agent: Agent) => void;
}

export function AgentTable({
  agents,
  selectedAgentId,
  onInspect,
  onSelect,
}: AgentTableProps) {
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/70">
      <table className="min-w-full divide-y divide-slate-800 text-left text-xs">
        <thead className="bg-slate-900 text-[11px] uppercase tracking-wider text-slate-400">
          <tr>
            <th className="px-4 py-3 font-semibold">Agent</th>
            <th className="px-4 py-3 font-semibold">Owner</th>
            <th className="px-4 py-3 font-semibold">Workflow Type</th>
            <th className="px-4 py-3 font-semibold">Version</th>
            <th className="px-4 py-3 font-semibold">Scopes</th>
            <th className="px-4 py-3 font-semibold">Status</th>
            <th className="px-4 py-3 text-right font-semibold">Actions</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/70">
          {agents.map((agent) => {
            const isDisabled = agent.status !== "active";
            const isSelected = selectedAgentId === agent.id;

            return (
              <tr
                key={agent.id}
                className={
                  isSelected
                    ? "bg-emerald-950/20"
                    : "transition hover:bg-slate-800/40"
                }
              >
                <td className="px-4 py-3">
                  <p className="font-semibold text-slate-100">{agent.name}</p>
                  <p className="mt-0.5 max-w-xs truncate text-slate-400">
                    {agent.description}
                  </p>
                </td>
                <td className="px-4 py-3 text-slate-300">{agent.owner}</td>
                <td className="px-4 py-3">
                  <span className="rounded bg-indigo-500/15 px-2 py-0.5 font-medium text-indigo-300">
                    {agent.workflow_type}
                  </span>
                </td>
                <td className="px-4 py-3 font-mono text-slate-300">
                  v{agent.version}
                </td>
                <td className="px-4 py-3">
                  <div className="flex max-w-xs flex-wrap gap-1">
                    {agent.scopes.map((scope) => (
                      <span
                        key={scope}
                        className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 font-mono text-[10px] text-slate-300"
                      >
                        {scope}
                      </span>
                    ))}
                  </div>
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase ${
                      isDisabled
                        ? "bg-rose-500/15 text-rose-300"
                        : "bg-emerald-500/15 text-emerald-300"
                    }`}
                  >
                    {agent.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  <div className="inline-flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onInspect(agent)}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-slate-200 hover:bg-slate-700"
                    >
                      <Eye className="h-3 w-3" />
                      Details
                    </button>
                    <button
                      type="button"
                      disabled={isDisabled}
                      onClick={() => onSelect(agent)}
                      className={`inline-flex items-center gap-1 rounded px-2.5 py-1 font-medium ${
                        isDisabled
                          ? "cursor-not-allowed bg-slate-800/50 text-slate-500"
                          : isSelected
                            ? "bg-emerald-600 text-white"
                            : "bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30"
                      }`}
                    >
                      {isDisabled ? (
                        <>
                          <Lock className="h-3 w-3" />
                          Disabled
                        </>
                      ) : (
                        <>
                          <CheckCircle2 className="h-3 w-3" />
                          {isSelected ? "Selected" : "Select"}
                        </>
                      )}
                    </button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
