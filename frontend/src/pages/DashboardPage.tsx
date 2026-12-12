import { ShieldAlert, ShieldCheck, Workflow } from "lucide-react";
import { HealthStatusCard } from "../components/HealthStatusCard";

const modules = [
  {
    title: "LangGraph Orchestration",
    description:
      "Separate Claims, KYC, and Fraud StateGraphs with persistent SQLite checkpoints.",
    status: "Skeleton Ready",
    icon: Workflow,
  },
  {
    title: "Central Checkpoint & Policy Gate",
    description:
      "JWT identity, minimum agent scopes, and deterministic YAML policy enforcement.",
    status: "Scheduled Next",
    icon: ShieldCheck,
  },
  {
    title: "Security Shield & Black Box Audit",
    description:
      "Untrusted input scanning, PII protection, and hash-chained audit logging.",
    status: "Scheduled Next",
    icon: ShieldAlert,
  },
];

export function DashboardPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <HealthStatusCard />

      <section aria-label="Architecture Modules">
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-400">
          Control Tower Architecture Foundation
        </h2>
        <div className="grid gap-4 md:grid-cols-3">
          {modules.map((mod) => {
            const Icon = mod.icon;
            return (
              <div
                key={mod.title}
                className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"
              >
                <div className="flex items-center justify-between">
                  <Icon className="h-5 w-5 text-emerald-400" />
                  <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-[11px] font-medium text-slate-300">
                    {mod.status}
                  </span>
                </div>
                <h3 className="mt-3 text-sm font-semibold text-slate-100">
                  {mod.title}
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-400">
                  {mod.description}
                </p>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
