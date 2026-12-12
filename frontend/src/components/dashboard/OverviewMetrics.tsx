import {
  Activity,
  Bot,
  CheckCircle2,
  Clock,
  FileText,
  Landmark,
  ShieldAlert,
} from "lucide-react";
import type { OverviewMetrics } from "../../api/taskService";

interface OverviewMetricsProps {
  metrics: OverviewMetrics;
}

export function OverviewMetricsGrid({ metrics }: OverviewMetricsProps) {
  const cards = [
    {
      label: "Total Claims",
      value: metrics.claim_tasks ?? metrics.total_claims,
      sub: "Submitted insurance claims",
      icon: FileText,
      color: "text-sky-400",
    },
    {
      label: "Bank Loan Applications",
      value: metrics.total_loans ?? 0,
      sub: `${metrics.approved_loans ?? 0} approved · ${metrics.rejected_loans ?? 0} rejected · ${metrics.pending_loans ?? 0} pending`,
      icon: Landmark,
      color: "text-emerald-400",
    },
    {
      label: "Running Tasks",
      value: metrics.running_tasks,
      sub: `${metrics.waiting_tasks} waiting approval`,
      icon: Activity,
      color: "text-indigo-400",
    },
    {
      label: "Completed Tasks",
      value: metrics.completed_tasks,
      sub: "Persisted via LangGraph",
      icon: CheckCircle2,
      color: "text-emerald-400",
    },
    {
      label: "Pending Approvals",
      value: metrics.pending_approvals,
      sub: "Human-in-the-loop queue",
      icon: Clock,
      color: "text-amber-400",
    },
    {
      label: "Security Alerts",
      value: metrics.security_alerts,
      sub: "Shield blocks & violations",
      icon: ShieldAlert,
      color: "text-rose-400",
    },
    {
      label: "Agent Health",
      value: `${metrics.active_agents}/${metrics.total_agents}`,
      sub: metrics.audit_chain_valid ? "Audit chain intact" : "Audit warning",
      icon: Bot,
      color: "text-emerald-400",
    },
  ];

  return (
    <div
      data-testid="overview-metrics-grid"
      className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
    >
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.label}
            className="rounded-xl border border-slate-800 bg-slate-900/75 p-4"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-400">
                {card.label}
              </span>
              <Icon className={`h-4 w-4 ${card.color}`} />
            </div>
            <p className="mt-2 text-2xl font-bold text-white">{card.value}</p>
            <p className="mt-1 text-[11px] text-slate-400">{card.sub}</p>
          </div>
        );
      })}
    </div>
  );
}
