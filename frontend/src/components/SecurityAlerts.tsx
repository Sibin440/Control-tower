import { ShieldAlert } from "lucide-react";
import type { SecurityEvent } from "../types/security";

interface SecurityAlertsProps {
  events: SecurityEvent[];
}

export function SecurityAlerts({ events }: SecurityAlertsProps) {
  const alerts = events.filter((e) => e.event_type !== "pii_masking");

  return (
    <section
      aria-label="Security Alerts"
      data-testid="security-alerts-panel"
      className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
    >
      <div className="mb-3 flex items-center gap-2">
        <ShieldAlert className="h-4 w-4 text-rose-400" />
        <h3 className="text-sm font-semibold text-white">
          Security Alerts &amp; HMAC Violations ({alerts.length})
        </h3>
      </div>

      {alerts.length === 0 ? (
        <p className="text-slate-400">No security alerts recorded.</p>
      ) : (
        <div className="space-y-2.5">
          {alerts.map((ev) => (
            <div
              key={ev.id}
              className="rounded-lg border border-rose-500/30 bg-rose-950/20 p-3.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-rose-500/20 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-rose-200">
                    {ev.alert_type}
                  </span>
                  <span className="text-slate-300">
                    Task: {ev.task_id ? `#${ev.task_id}` : "N/A"}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                    doc: {ev.document_status}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-amber-300">
                    quarantine: {ev.quarantine_status}
                  </span>
                </div>
                <span className="font-mono text-[10px] text-slate-400">
                  {new Date(ev.created_at).toLocaleString()}
                </span>
              </div>

              <ul className="mt-2 list-disc space-y-0.5 pl-4 text-rose-100/90">
                {ev.detection_reasons.map((reason, i) => (
                  <li key={i}>{reason}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
