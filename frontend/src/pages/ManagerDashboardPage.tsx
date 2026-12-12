import { useMemo, useState } from "react";
import {
  CheckCircle2,
  Radio,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { loanService, type LoanApplication } from "../api/loanService";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { VerificationReportCard } from "../components/VerificationReportCard";
import { useLoanStream } from "../hooks/useLoanStream";

type ManagerTab = "escalated" | "approved" | "rejected" | "all";

export function ManagerDashboardPage() {
  const { applications, connected, loading, error, refresh } = useLoanStream({
    workflowMode: "two_tier",
  });

  const [tab, setTab] = useState<ManagerTab>("escalated");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [auditNote, setAuditNote] = useState("");
  const [acting, setActing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const escalatedOrAudited = useMemo(
    () =>
      applications.filter(
        (a) =>
          a.status === "escalated_to_manager" ||
          a.agent_decision === "rejected_forwarded" ||
          Boolean(a.manager_decision)
      ),
    [applications]
  );

  const stats = useMemo(
    () => ({
      escalated: escalatedOrAudited.filter((a) => a.status === "escalated_to_manager")
        .length,
      approved: escalatedOrAudited.filter((a) => a.manager_decision === "approved")
        .length,
      rejected: escalatedOrAudited.filter((a) => a.manager_decision === "rejected")
        .length,
      total: escalatedOrAudited.length,
    }),
    [escalatedOrAudited]
  );

  const filtered = useMemo(() => {
    switch (tab) {
      case "escalated":
        return escalatedOrAudited.filter((a) => a.status === "escalated_to_manager");
      case "approved":
        return escalatedOrAudited.filter((a) => a.manager_decision === "approved");
      case "rejected":
        return escalatedOrAudited.filter((a) => a.manager_decision === "rejected");
      default:
        return escalatedOrAudited;
    }
  }, [escalatedOrAudited, tab]);

  const selected: LoanApplication | null =
    filtered.find((a) => a.id === selectedId) ?? filtered[0] ?? null;

  const handleManagerDecision = async (decision: "approved" | "rejected") => {
    if (!selected) return;
    setActing(true);
    setActionError(null);
    setFeedback(null);
    try {
      const updated = await loanService.submitManagerDecision(
        selected.id,
        decision,
        auditNote
      );
      setFeedback(
        decision === "approved"
          ? `Bank Manager audit approved ${updated.application_number}.`
          : `Bank Manager audit rejected ${updated.application_number}.`
      );
      setAuditNote("");
      await refresh();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ??
        (err instanceof Error ? err.message : "Manager decision failed");
      setActionError(msg);
    } finally {
      setActing(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6" data-testid="manager-dashboard">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <ShieldCheck className="h-5 w-5 text-amber-400" />
            Bank Manager Audit &amp; Escalation Desk
          </h2>
          <p className="text-xs text-slate-400">
            Audit applications rejected at the Loan Agent level due to document mismatches,
            missing information, or policy violations, and issue final approval or rejection.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
              connected
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-slate-700 bg-slate-800 text-slate-400"
            }`}
          >
            <Radio className="h-3 w-3" />
            {connected ? "Live Audit Stream" : "Sync Ready"}
          </span>
          <button
            type="button"
            onClick={() => void refresh()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid gap-3 sm:grid-cols-4 text-xs">
        {[
          { label: "Pending Manager Audit", value: stats.escalated, tone: "text-amber-300" },
          { label: "Manager Approved", value: stats.approved, tone: "text-emerald-300" },
          { label: "Manager Rejected", value: stats.rejected, tone: "text-rose-300" },
          { label: "Total Escalations", value: stats.total, tone: "text-slate-200" },
        ].map((k) => (
          <div
            key={k.label}
            className="rounded-xl border border-slate-800 bg-slate-900/70 p-3.5"
          >
            <p className="text-slate-400">{k.label}</p>
            <p className={`mt-1 text-xl font-bold ${k.tone}`}>{k.value}</p>
          </div>
        ))}
      </div>

      {(error || actionError) && <ErrorBanner message={actionError || error || ""} />}
      {feedback && (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200"
        >
          {feedback}
        </div>
      )}

      {/* Filter Tabs */}
      <div className="flex flex-wrap gap-2 text-xs">
        {(
          [
            { key: "escalated", label: "Escalated for Audit" },
            { key: "approved", label: "Manager Approved" },
            { key: "rejected", label: "Manager Rejected" },
            { key: "all", label: "All Escalated History" },
          ] as Array<{ key: ManagerTab; label: string }>
        ).map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={`rounded-lg border px-3 py-1.5 font-medium transition ${
              tab === t.key
                ? "border-amber-500/60 bg-amber-500/15 text-amber-200"
                : "border-slate-800 bg-slate-900 text-slate-400 hover:text-slate-200"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/70 p-4 lg:col-span-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Escalation Audit Queue ({filtered.length})
          </h3>
          {filtered.length === 0 ? (
            <p className="py-8 text-center text-xs text-slate-500">
              No escalated applications in this queue.
            </p>
          ) : (
            <div className="space-y-2">
              {filtered.map((app) => (
                <button
                  key={app.id}
                  type="button"
                  onClick={() => setSelectedId(app.id)}
                  className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                    selected?.id === app.id
                      ? "border-amber-500/60 bg-amber-500/10"
                      : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-white">
                      {app.application_number}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-amber-300">
                      {app.status.replace(/_/g, " ")}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-200">{app.applicant_name}</p>
                  <p className="text-[11px] text-slate-400">
                    Escalated by: {app.agent_reviewer || "loan.agent"} | INR{" "}
                    {app.requested_amount.toLocaleString()}
                  </p>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-3">
          {!selected ? (
            <p className="py-10 text-center text-xs text-slate-500">
              Select an escalated application to perform manager-level auditing.
            </p>
          ) : (
            <>
              <VerificationReportCard app={selected} />

              {selected.status === "escalated_to_manager" && (
                <div className="space-y-3 rounded-xl border border-amber-500/30 bg-slate-950/80 p-4 text-xs">
                  <p className="font-semibold text-amber-200">
                    Bank Manager Final Audit Decision
                  </p>
                  <textarea
                    rows={2}
                    aria-label="Manager audit justification"
                    placeholder="Enter final audit findings and approval/rejection justification..."
                    value={auditNote}
                    onChange={(e) => setAuditNote(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
                  />
                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      disabled={acting}
                      onClick={() => void handleManagerDecision("approved")}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Final Approve Application
                    </button>
                    <button
                      type="button"
                      disabled={acting}
                      onClick={() => void handleManagerDecision("rejected")}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-rose-500 px-4 py-2 font-semibold text-white hover:bg-rose-400 disabled:opacity-50"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Final Reject Application
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
