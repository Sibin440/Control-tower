import { Hash } from "lucide-react";
import type { AuditEvent } from "../types/audit";

interface AuditEventDetailsProps {
  event: AuditEvent | null;
}

export function AuditEventDetails({ event }: AuditEventDetailsProps) {
  if (!event) {
    return (
      <section className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-400">
        Select an audit event from the timeline to inspect its SHA-256 hash
        linkage, agent/node identity, input/output summaries, and decision reason.
      </section>
    );
  }

  return (
    <section
      aria-label="Audit Event Details"
      data-testid="audit-event-details"
      className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
    >
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <h3 className="text-sm font-semibold text-white">
            Event #{event.sequence_no} — {event.action}
          </h3>
          <p className="mt-0.5 font-mono text-[11px] text-slate-400">
            {event.event_id ?? `id:${event.id}`} | {event.event_type}
          </p>
        </div>
        <span className="rounded bg-slate-800 px-2.5 py-0.5 font-semibold text-slate-200">
          {event.decision}
        </span>
      </div>

      <div className="grid gap-2 sm:grid-cols-2">
        <div>
          <span className="text-slate-400">Task ID:</span>{" "}
          <span className="font-mono text-slate-200">
            {event.task_id ?? "N/A"}
          </span>
        </div>
        <div>
          <span className="text-slate-400">Thread ID:</span>{" "}
          <span className="font-mono text-slate-200">
            {event.thread_id ?? "N/A"}
          </span>
        </div>
        <div>
          <span className="text-slate-400">Agent / Actor:</span>{" "}
          <span className="text-slate-100">
            {event.agent_id ?? event.actor_id}
          </span>
        </div>
        <div>
          <span className="text-slate-400">Node:</span>{" "}
          <span className="font-mono text-indigo-300">
            {event.node_name ?? "N/A"}
          </span>
        </div>
        <div className="sm:col-span-2">
          <span className="text-slate-400">Timestamp:</span>{" "}
          <span className="text-slate-200">
            {new Date(event.created_at).toLocaleString()}
          </span>
        </div>
        <div className="sm:col-span-2">
          <span className="text-slate-400">Reason:</span>{" "}
          <span className="text-slate-100">{event.reason || "—"}</span>
        </div>
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 font-mono text-[11px]">
        <p className="mb-1 flex items-center gap-1 font-sans font-semibold text-slate-300">
          <Hash className="h-3.5 w-3.5 text-emerald-400" />
          SHA-256 Chain Linkage
        </p>
        <p className="truncate text-slate-400">prev: {event.prev_hash}</p>
        <p className="mt-0.5 truncate text-emerald-300">
          curr: {event.record_hash}
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="mb-1 font-semibold text-slate-300">Input Summary</p>
          <pre className="overflow-x-auto font-mono text-[10px] text-slate-300">
            {JSON.stringify(event.input_summary ?? {}, null, 2)}
          </pre>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="mb-1 font-semibold text-slate-300">Output Summary</p>
          <pre className="overflow-x-auto font-mono text-[10px] text-slate-300">
            {JSON.stringify(event.output_summary ?? {}, null, 2)}
          </pre>
        </div>
      </div>
    </section>
  );
}
