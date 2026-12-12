import type { AuditEvent } from "../types/audit";

interface AuditTimelineProps {
  events: AuditEvent[];
  selectedEventId: number | null;
  onSelectEvent: (ev: AuditEvent) => void;
}

export function AuditTimeline({
  events,
  selectedEventId,
  onSelectEvent,
}: AuditTimelineProps) {
  return (
    <section
      aria-label="Audit Timeline"
      data-testid="audit-timeline"
      className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs"
    >
      <h3 className="mb-3 text-sm font-semibold text-white">
        Black Box Timeline ({events.length})
      </h3>

      {events.length === 0 ? (
        <p className="text-slate-400">No audit events recorded yet.</p>
      ) : (
        <div className="max-h-[540px] space-y-2 overflow-y-auto pr-1">
          {events.map((ev) => {
            const selected = selectedEventId === ev.id;
            return (
              <button
                key={ev.id}
                type="button"
                onClick={() => onSelectEvent(ev)}
                className={`w-full rounded-lg border p-3 text-left transition ${
                  selected
                    ? "border-emerald-500/60 bg-emerald-950/20"
                    : "border-slate-800 bg-slate-950/70 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11px] font-semibold text-indigo-300">
                    #{ev.sequence_no} {ev.event_type}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      ev.decision === "ALLOW"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : ev.decision === "NEEDS_APPROVAL"
                          ? "bg-amber-500/15 text-amber-300"
                          : "bg-rose-500/15 text-rose-300"
                    }`}
                  >
                    {ev.decision}
                  </span>
                </div>

                <p className="mt-1 text-slate-200">
                  {ev.agent_id ?? ev.actor_id}
                  {ev.node_name ? ` → ${ev.node_name}` : ""}
                </p>
                <p className="mt-0.5 truncate text-[11px] text-slate-400">
                  {ev.reason || ev.action}
                </p>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
