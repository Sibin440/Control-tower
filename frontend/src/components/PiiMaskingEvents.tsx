import { EyeOff } from "lucide-react";
import type { SecurityEvent } from "../types/security";

interface PiiMaskingEventsProps {
  events: SecurityEvent[];
}

export function PiiMaskingEvents({ events }: PiiMaskingEventsProps) {
  return (
    <section
      aria-label="PII Masking Events"
      data-testid="pii-masking-panel"
      className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
    >
      <div className="mb-3 flex items-center gap-2">
        <EyeOff className="h-4 w-4 text-sky-400" />
        <h3 className="text-sm font-semibold text-white">
          PII Masking Events ({events.length})
        </h3>
      </div>

      {events.length === 0 ? (
        <p className="text-slate-400">No PII masking events recorded yet.</p>
      ) : (
        <div className="space-y-2">
          {events.map((ev) => (
            <div
              key={ev.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2.5"
            >
              <div>
                <p className="font-medium text-sky-300">
                  {ev.masked_summary ?? ev.detection_reasons.join(", ")}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-400">
                  Source: {ev.source_name} | Task:{" "}
                  {ev.task_id ? `#${ev.task_id}` : "N/A"} | Status:{" "}
                  {ev.document_status}
                </p>
              </div>
              <span className="font-mono text-[10px] text-slate-500">
                {new Date(ev.created_at).toLocaleString()}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
