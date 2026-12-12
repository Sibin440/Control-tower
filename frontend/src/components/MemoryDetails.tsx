import { Clock, Database, Lock } from "lucide-react";
import type { MemoryRecord } from "../types/memory";

interface MemoryDetailsProps {
  record: MemoryRecord | null;
  expiring: boolean;
  onExpire: (memoryId: string) => void;
}

export function MemoryDetails({
  record,
  expiring,
  onExpire,
}: MemoryDetailsProps) {
  if (!record) {
    return (
      <section className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-400">
        Select a memory entry to inspect its namespace, owner, expiry, and
        authorized context payload.
      </section>
    );
  }

  const isRestricted = record.sensitivity === "restricted";

  return (
    <section
      aria-label="Memory Details"
      data-testid="memory-details-panel"
      className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
    >
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-white">{record.key}</h3>
          </div>
          <p className="mt-1 font-mono text-[11px] text-slate-400">
            {record.memory_id} | {record.namespace}
          </p>
        </div>

        <span
          className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase ${
            isRestricted
              ? "bg-rose-500/20 text-rose-300"
              : "bg-sky-500/15 text-sky-300"
          }`}
        >
          {record.sensitivity}
        </span>
      </div>

      <div className="grid gap-2 sm:grid-cols-2">
        <div>
          <span className="text-slate-400">Owner:</span>{" "}
          <span className="text-slate-100">{record.owner_id}</span>
        </div>
        <div>
          <span className="text-slate-400">Team:</span>{" "}
          <span className="text-slate-100">{record.team}</span>
        </div>
        <div>
          <span className="text-slate-400">Agent ID:</span>{" "}
          <span className="font-mono text-slate-200">
            {record.agent_id ?? "N/A"}
          </span>
        </div>
        <div>
          <span className="text-slate-400">Source Task ID:</span>{" "}
          <span className="font-mono text-slate-200">
            {record.source_task_id ?? "N/A"}
          </span>
        </div>
        <div className="sm:col-span-2">
          <span className="text-slate-400">Expires At:</span>{" "}
          <span className="text-slate-200">
            {record.expires_at
              ? new Date(record.expires_at).toLocaleString()
              : "No expiry set"}
          </span>
        </div>
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5">
        <p className="mb-1.5 flex items-center gap-1.5 font-semibold text-slate-300">
          {isRestricted && <Lock className="h-3.5 w-3.5 text-rose-400" />}
          Stored Context Value
        </p>
        {isRestricted ? (
          <p className="font-mono text-rose-300">[RESTRICTED_VALUE_HIDDEN]</p>
        ) : (
          <pre className="overflow-x-auto font-mono text-[11px] text-slate-200">
            {JSON.stringify(record.value, null, 2)}
          </pre>
        )}
      </div>

      <div className="flex justify-end">
        <button
          type="button"
          disabled={expiring || record.is_expired}
          onClick={() => onExpire(record.memory_id)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 font-medium text-amber-300 hover:bg-amber-500/20 disabled:opacity-50"
        >
          <Clock className="h-3.5 w-3.5" />
          {record.is_expired ? "Expired" : expiring ? "Expiring..." : "Expire Memory"}
        </button>
      </div>
    </section>
  );
}
