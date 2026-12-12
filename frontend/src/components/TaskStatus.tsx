import {
  AlertOctagon,
  CheckCircle2,
  Clock,
  Loader2,
  ShieldAlert,
} from "lucide-react";

interface TaskStatusProps {
  status: string;
  currentNode?: string | null;
}

export function TaskStatus({ status, currentNode }: TaskStatusProps) {
  const styles: Record<string, { badge: string; icon: typeof Clock; label: string }> = {
    completed: {
      badge: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
      icon: CheckCircle2,
      label: "Completed",
    },
    waiting_approval: {
      badge: "border-amber-500/30 bg-amber-500/15 text-amber-300",
      icon: Clock,
      label: "Waiting Approval",
    },
    quarantined: {
      badge: "border-rose-500/40 bg-rose-500/15 text-rose-300",
      icon: ShieldAlert,
      label: "Quarantined",
    },
    failed: {
      badge: "border-rose-500/40 bg-rose-500/15 text-rose-300",
      icon: AlertOctagon,
      label: "Failed",
    },
    running: {
      badge: "border-sky-500/30 bg-sky-500/15 text-sky-300",
      icon: Loader2,
      label: "Running",
    },
  };

  const config = styles[status] ?? styles.running;
  const Icon = config.icon;

  return (
    <div className="inline-flex flex-wrap items-center gap-2">
      <span
        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${config.badge}`}
      >
        <Icon className={`h-3 w-3 ${status === "running" ? "animate-spin" : ""}`} />
        {config.label}
      </span>
      {currentNode && (
        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
          stage: {currentNode}
        </span>
      )}
    </div>
  );
}
