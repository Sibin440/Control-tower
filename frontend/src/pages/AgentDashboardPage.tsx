import { useMemo, useState } from "react";
import {
  ArrowUpRight,
  CheckCircle2,
  ClipboardCheck,
  Radio,
  RefreshCw,
} from "lucide-react";
import { loanService, type LoanApplication } from "../api/loanService";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { VerificationReportCard } from "../components/VerificationReportCard";
import { useLoanStream } from "../hooks/useLoanStream";

type FilterTab = "pending" | "matched" | "issues" | "escalated" | "all";

export function AgentDashboardPage() {
  const { applications, connected, loading, error, refresh } = useLoanStream({
    workflowMode: "two_tier",
  });

  const [tab, setTab] = useState<FilterTab>("pending");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [note, setNote] = useState("");
  const [acting, setActing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const stats = useMemo(() => {
    const pending = applications.filter((a) => a.status === "pending_agent_review");
    return {
      pending: pending.length,
      readyToApprove: pending.filter((a) => a.verification_report?.all_requirements_met)
        .length,
      issuesDetected: pending.filter(
        (a) => a.verification_report && !a.verification_report.all_requirements_met
      ).length,
      approved: applications.filter((a) => a.agent_decision === "approved").length,
      escalated: applications.filter((a) => a.status === "escalated_to_manager").length,
    };
  }, [applications]);

  const filtered = useMemo(() => {
    switch (tab) {
      case "pending":
        return applications.filter((a) => a.status === "pending_agent_review");
      case "matched":
        return applications.filter(
          (a) =>
            a.status === "pending_agent_review" &&
            Boolean(a.verification_report?.all_requirements_met)
        );
      case "issues":
        return applications.filter(
          (a) =>
            a.status === "pending_agent_review" &&
            a.verification_report &&
            !a.verification_report.all_requirements_met
        );
      case "escalated":
        return applications.filter((a) => a.status === "escalated_to_manager");
      default:
        return applications;
    }
  }, [applications, tab]);

  const selected: LoanApplication | null =
    filtered.find((a) => a.id === selectedId) ?? filtered[0] ?? null;

  const canApprove =
    selected?.status === "pending_agent_review" &&
    Boolean(selected.verification_report?.all_requirements_met);

  const handleDecision = async (decision: "approved" | "reject_and_escalate") => {
    if (!selected) return;
    setActing(true);
    setActionError(null);
    setFeedback(null);
    try {
      const updated = await loanService.submitAgentDecision(
        selected.id,
        decision,
        note
      );
      setFeedback(
        decision === "approved"
          ? `Application ${updated.application_number} approved by Loan Agent.`
          : `Application ${updated.application_number} rejected at agent level and forwarded to Bank Manager.`
      );
      setNote("");
      await refresh();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ??
        (err instanceof Error ? err.message : "Agent action failed");
      setActionError(msg);
    } finally {
      setActing(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6" data-testid="agent-dashboard">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <ClipboardCheck className="h-5 w-5 text-sky-400" />
            Loan Agent Verification Desk
          </h2>
          <p className="text-xs text-slate-400">
            Review AI &amp; OCR verification reports. Approve when all documents match bank
            policy, or reject at agent level and forward to the Bank Manager for audit.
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
            {connected ? "Live Queue" : "Sync Ready"}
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

      {/* KPI Cards */}
      <div className="grid gap-3 sm:grid-cols-5 text-xs">
        {[
          { label: "Pending Agent Review", value: stats.pending, tone: "text-sky-300" },
          { label: "Ready to Approve", value: stats.readyToApprove, tone: "text-emerald-300" },
          { label: "Issues Detected", value: stats.issuesDetected, tone: "text-amber-300" },
          { label: "Approved by Agent", value: stats.approved, tone: "text-emerald-400" },
          { label: "Forwarded to Manager", value: stats.escalated, tone: "text-orange-300" },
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
            { key: "pending", label: "Pending Review" },
            { key: "matched", label: "All Matched (Approvable)" },
            { key: "issues", label: "Mismatches / Violations" },
            { key: "escalated", label: "Forwarded to Manager" },
            { key: "all", label: "All Applications" },
          ] as Array<{ key: FilterTab; label: string }>
        ).map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={`rounded-lg border px-3 py-1.5 font-medium transition ${
              tab === t.key
                ? "border-sky-500/60 bg-sky-500/15 text-sky-200"
                : "border-slate-800 bg-slate-900 text-slate-400 hover:text-slate-200"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Queue List */}
        <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/70 p-4 lg:col-span-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Agent Queue ({filtered.length})
          </h3>
          {filtered.length === 0 ? (
            <p className="py-8 text-center text-xs text-slate-500">
              No loan applications in this view.
            </p>
          ) : (
            <div className="space-y-2">
              {filtered.map((app) => {
                const met = Boolean(app.verification_report?.all_requirements_met);
                return (
                  <button
                    key={app.id}
                    type="button"
                    onClick={() => setSelectedId(app.id)}
                    className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                      selected?.id === app.id
                        ? "border-sky-500/60 bg-sky-500/10"
                        : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-white">
                        {app.application_number}
                      </span>
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          met
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {met ? "Docs Matched" : "Issues Detected"}
                      </span>
                    </div>
                    <p className="mt-1 text-slate-200">{app.applicant_name}</p>
                    <p className="text-[11px] text-slate-400">
                      INR {app.requested_amount.toLocaleString()} | Status:{" "}
                      {app.status.replace(/_/g, " ")}
                    </p>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        {/* Verification Dossier + Agent Decision Controls */}
        <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-3">
          {!selected ? (
            <p className="py-10 text-center text-xs text-slate-500">
              Select a loan application to review its AI/OCR verification report.
            </p>
          ) : (
            <>
              <VerificationReportCard app={selected} />

              {selected.status === "pending_agent_review" && (
                <div className="space-y-3 rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-xs">
                  <p className="font-semibold text-white">
                    Loan Agent Decision
                  </p>
                  {!canApprove && (
                    <p className="rounded border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-amber-200">
                      Document mismatches, missing information, or policy violations were
                      detected. Agent approval is disabled — reject at agent level and forward
                      to the Bank Manager for further auditing.
                    </p>
                  )}
                  <textarea
                    rows={2}
                    aria-label="Agent review notes"
                    placeholder="Enter verification notes or mismatch/policy rejection remarks..."
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
                  />
                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      disabled={acting || !canApprove}
                      onClick={() => void handleDecision("approved")}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Approve Application
                    </button>
                    <button
                      type="button"
                      disabled={acting}
                      onClick={() => void handleDecision("reject_and_escalate")}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-50"
                    >
                      <ArrowUpRight className="h-3.5 w-3.5" />
                      Reject &amp; Forward to Bank Manager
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
