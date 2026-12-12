import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  FileText,
  Landmark,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { claimsService } from "../api/claimsService";
import { loanService, type LoanApplication } from "../api/loanService";
import { ClaimDetails } from "../components/ClaimDetails";
import { ClaimUpload } from "../components/ClaimUpload";
import { TaskList } from "../components/TaskList";
import { VerificationReportCard } from "../components/VerificationReportCard";
import type {
  ApprovalRecord,
  ClaimRecord,
  WorkflowTask,
} from "../types/claims";

type DeskTab = "insurance" | "loans";
type LoanStatusFilter = "all" | "rejected" | "pending" | "approved";

export function ClaimsPage() {
  const [activeTab, setActiveTab] = useState<DeskTab>("insurance");
  const [claims, setClaims] = useState<ClaimRecord[]>([]);
  const [tasks, setTasks] = useState<WorkflowTask[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRecord[]>([]);
  const [selectedTask, setSelectedTask] = useState<WorkflowTask | null>(null);

  const [loans, setLoans] = useState<LoanApplication[]>([]);
  const [loanFilter, setLoanFilter] = useState<LoanStatusFilter>("all");
  const [selectedLoanId, setSelectedLoanId] = useState<number | null>(null);
  const [loanNote, setLoanNote] = useState<string>("");

  const [loading, setLoading] = useState<boolean>(true);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [actionLoading, setActionLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [claimRows, taskRows, approvalRows, loanRows] = await Promise.all([
        claimsService.listClaims(50),
        claimsService.listTasks("claims"),
        claimsService.listApprovals(),
        loanService.listApplications().catch(() => [] as LoanApplication[]),
      ]);
      setClaims(claimRows);
      setTasks(taskRows);
      setApprovals(approvalRows);
      setLoans(loanRows);
      if (selectedTask) {
        const updated = taskRows.find((t) => t.id === selectedTask.id);
        if (updated) setSelectedTask(updated);
      } else if (taskRows.length > 0) {
        setSelectedTask(taskRows[0]);
      }
      if (loanRows.length > 0 && selectedLoanId === null) {
        setSelectedLoanId(loanRows[0].id);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load Claims & Loan Desk data"
      );
    } finally {
      setLoading(false);
    }
  }, [selectedTask, selectedLoanId]);

  useEffect(() => {
    void loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSubmitSynthetic = async (
    claimId: number,
    officerId: string,
    notes: string
  ) => {
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await claimsService.submitSyntheticClaim({
        claim_id: claimId,
        officer_id: officerId,
        document_text: notes,
      });
      setFeedback(`Submitted ${res.task_code} (thread: ${res.thread_id})`);
      const detail = await claimsService.getTask(res.task_id);
      setSelectedTask(detail);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Claim submission failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitPdf = async (
    file: File,
    officerId: string,
    amount?: string
  ) => {
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("officer_id", officerId);
      if (amount) fd.append("claimed_amount", amount);
      const res = await claimsService.submitPdfClaim(fd);
      setFeedback(`PDF Claim submitted as ${res.task_code}`);
      const detail = await claimsService.getTask(res.task_id);
      setSelectedTask(detail);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF claim upload failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleApprove = async (approvalId: number) => {
    setActionLoading(true);
    setError(null);
    try {
      const res = await claimsService.approveTask(approvalId, "Approved via Claims Console");
      setFeedback(res.message);
      setSelectedTask(res.task);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setActionLoading(false);
    }
  };

  const handleReject = async (approvalId: number) => {
    setActionLoading(true);
    setError(null);
    try {
      const res = await claimsService.rejectTask(approvalId, "Rejected via Claims Console");
      setFeedback(res.message);
      setSelectedTask(res.task);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rejection failed");
    } finally {
      setActionLoading(false);
    }
  };

  const pendingApprovalForSelected = selectedTask
    ? approvals.find(
        (a) => a.task_id === selectedTask.id && a.status === "pending"
      ) ?? null
    : null;

  const filteredLoans = useMemo(() => {
    return loans.filter((l) => {
      if (loanFilter === "rejected") {
        return l.status === "rejected" || l.status === "quarantined";
      }
      if (loanFilter === "pending") {
        return (
          l.status === "pending_agent_review" ||
          l.status === "escalated_to_manager" ||
          l.status === "waiting_approval" ||
          l.status === "running"
        );
      }
      if (loanFilter === "approved") {
        return l.status === "approved";
      }
      return true;
    });
  }, [loans, loanFilter]);

  const selectedLoan =
    filteredLoans.find((l) => l.id === selectedLoanId) ?? filteredLoans[0] ?? null;

  const pendingLoanApproval = selectedLoan?.task_id
    ? approvals.find(
        (a) => a.task_id === selectedLoan.task_id && a.status === "pending"
      ) ?? null
    : null;

  const handleLoanOfficerAction = async (
    loan: LoanApplication,
    action:
      | "agent_approve"
      | "agent_escalate"
      | "manager_approve"
      | "manager_reject"
      | "interrupt_approve"
      | "interrupt_reject"
  ) => {
    setActionLoading(true);
    setError(null);
    setFeedback(null);
    try {
      if (action === "interrupt_approve" && pendingLoanApproval) {
        const res = await claimsService.approveTask(
          pendingLoanApproval.id,
          loanNote.trim() || "Loan approved via Claims & Loan Desk"
        );
        setFeedback(res.message || `Loan ${loan.application_number} approved.`);
      } else if (action === "interrupt_reject" && pendingLoanApproval) {
        const res = await claimsService.rejectTask(
          pendingLoanApproval.id,
          loanNote.trim() || "Loan rejected via Claims & Loan Desk"
        );
        setFeedback(res.message || `Loan ${loan.application_number} rejected.`);
      } else if (action === "agent_approve") {
        const res = await loanService.submitAgentDecision(loan.id, "approved", loanNote);
        setFeedback(`Loan ${res.application_number} approved.`);
      } else if (action === "agent_escalate") {
        const res = await loanService.submitAgentDecision(
          loan.id,
          "reject_and_escalate",
          loanNote
        );
        setFeedback(`Loan ${res.application_number} rejected at agent level and escalated to Bank Manager.`);
      } else if (action === "manager_approve") {
        const res = await loanService.submitManagerDecision(loan.id, "approved", loanNote);
        setFeedback(`Loan ${res.application_number} approved by Bank Manager.`);
      } else {
        const res = await loanService.submitManagerDecision(loan.id, "rejected", loanNote);
        setFeedback(`Loan ${res.application_number} rejected by Bank Manager.`);
      }
      setLoanNote("");
      await loadData();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        (err instanceof Error ? err.message : "Loan review action failed");
      setError(msg);
    } finally {
      setActionLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header & Unified Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <FileText className="h-5 w-5 text-emerald-400" />
            Claims &amp; Loan Desk
          </h2>
          <p className="text-xs text-slate-400">
            Review and approve Insurance Claims as well as Bank Loan applications,
            including rejected/flagged loan reasons and full multi-agent audit details.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-700 bg-slate-900 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setActiveTab("insurance")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition ${
                activeTab === "insurance"
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              <FileText className="h-3.5 w-3.5" />
              Insurance Claims ({tasks.length})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("loans")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition ${
                activeTab === "loans"
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              <Landmark className="h-3.5 w-3.5" />
              Bank Loan Reviews ({loans.length})
            </button>
          </div>
          <button
            type="button"
            onClick={() => void loadData()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200"
        >
          {error}
        </div>
      )}

      {feedback && (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200"
        >
          {feedback}
        </div>
      )}

      {activeTab === "insurance" ? (
        <>
          <ClaimUpload
            claims={claims}
            submitting={submitting}
            onSubmitSynthetic={handleSubmitSynthetic}
            onSubmitPdf={handleSubmitPdf}
          />

          <div className="grid gap-6 lg:grid-cols-5">
            <div className="lg:col-span-2">
              <TaskList
                tasks={tasks}
                selectedTaskId={selectedTask?.id ?? null}
                loading={loading}
                onSelectTask={setSelectedTask}
                onRefresh={() => void loadData()}
              />
            </div>
            <div className="lg:col-span-3">
              <ClaimDetails
                task={selectedTask}
                pendingApproval={pendingApprovalForSelected}
                actionLoading={actionLoading}
                onApprove={handleApprove}
                onReject={handleReject}
              />
            </div>
          </div>
        </>
      ) : (
        <div className="space-y-4" data-testid="claims-loan-reviews-tab">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {(
              [
                { id: "all", label: `All Loans (${loans.length})` },
                {
                  id: "rejected",
                  label: `Rejected / Quarantined (${loans.filter((l) => l.status === "rejected" || l.status === "quarantined").length})`,
                },
                {
                  id: "pending",
                  label: `Pending / Escalated (${loans.filter((l) => ["pending_agent_review", "escalated_to_manager", "waiting_approval", "running"].includes(l.status)).length})`,
                },
                {
                  id: "approved",
                  label: `Approved (${loans.filter((l) => l.status === "approved").length})`,
                },
              ] as const
            ).map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setLoanFilter(f.id)}
                className={`rounded-lg border px-3 py-1.5 font-medium transition ${
                  loanFilter === f.id
                    ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
                    : "border-slate-800 bg-slate-900/70 text-slate-400 hover:text-slate-200"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          <div className="grid gap-6 lg:grid-cols-5">
            <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/70 p-4 lg:col-span-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Bank Loan Applications ({filteredLoans.length})
              </h3>
              {filteredLoans.length === 0 ? (
                <p className="py-8 text-center text-xs text-slate-500">
                  No loan applications match this filter.
                </p>
              ) : (
                <div className="space-y-2">
                  {filteredLoans.map((loan) => {
                    const statusTone =
                      loan.status === "approved"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : loan.status === "rejected" || loan.status === "quarantined"
                          ? "bg-rose-500/15 text-rose-300"
                          : "bg-amber-500/15 text-amber-300";
                    return (
                      <button
                        key={loan.id}
                        type="button"
                        onClick={() => setSelectedLoanId(loan.id)}
                        className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                          selectedLoan?.id === loan.id
                            ? "border-emerald-500/60 bg-emerald-500/10"
                            : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-white">
                            {loan.application_number}
                          </span>
                          <span
                            className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${statusTone}`}
                          >
                            {loan.status.replace(/_/g, " ")}
                          </span>
                        </div>
                        <p className="mt-1 font-medium text-slate-200">
                          {loan.applicant_name}
                        </p>
                        <p className="text-[11px] text-slate-400">
                          INR {loan.requested_amount.toLocaleString()} | DTI{" "}
                          {(loan.dti_ratio * 100).toFixed(1)}% |{" "}
                          {loan.loan_type.replace(/_/g, " ")}
                        </p>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-3">
              {!selectedLoan ? (
                <p className="py-10 text-center text-xs text-slate-500">
                  Select a loan application to inspect its verification report, rejection
                  reason, responsible agent, and complete decision history.
                </p>
              ) : (
                <>
                  <VerificationReportCard app={selectedLoan} />

                  {(selectedLoan.status === "pending_agent_review" ||
                    selectedLoan.status === "escalated_to_manager" ||
                    selectedLoan.status === "waiting_approval") && (
                    <div className="space-y-3 rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs">
                      <p className="font-semibold text-white">
                        Officer Review &amp; Decision Actions
                      </p>
                      <textarea
                        rows={2}
                        placeholder="Add officer remarks or audit notes..."
                        value={loanNote}
                        onChange={(e) => setLoanNote(e.target.value)}
                        className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100 placeholder:text-slate-500"
                      />
                      <div className="flex flex-wrap gap-2">
                        {selectedLoan.status === "waiting_approval" ? (
                          pendingLoanApproval ? (
                            <>
                              <button
                                type="button"
                                disabled={actionLoading}
                                onClick={() =>
                                  void handleLoanOfficerAction(selectedLoan, "interrupt_approve")
                                }
                                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                Approve Loan
                              </button>
                              <button
                                type="button"
                                disabled={actionLoading}
                                onClick={() =>
                                  void handleLoanOfficerAction(selectedLoan, "interrupt_reject")
                                }
                                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 font-semibold text-rose-200 hover:bg-rose-500/25 disabled:opacity-50"
                              >
                                <XCircle className="h-3.5 w-3.5" />
                                Reject Loan
                              </button>
                            </>
                          ) : (
                            <p className="text-amber-300">
                              No pending approval record found for task #{selectedLoan.task_id}. Try clicking Refresh.
                            </p>
                          )
                        ) : selectedLoan.status === "pending_agent_review" ? (
                          <>
                            <button
                              type="button"
                              disabled={
                                actionLoading ||
                                !selectedLoan.verification_report?.all_requirements_met
                              }
                              onClick={() =>
                                void handleLoanOfficerAction(selectedLoan, "agent_approve")
                              }
                              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Approve Loan
                            </button>
                            <button
                              type="button"
                              disabled={actionLoading}
                              onClick={() =>
                                void handleLoanOfficerAction(selectedLoan, "agent_escalate")
                              }
                              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 font-semibold text-amber-200 hover:bg-amber-500/25"
                            >
                              <XCircle className="h-3.5 w-3.5" />
                              Reject &amp; Forward to Manager
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              disabled={actionLoading}
                              onClick={() =>
                                void handleLoanOfficerAction(selectedLoan, "manager_approve")
                              }
                              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Final Approve
                            </button>
                            <button
                              type="button"
                              disabled={actionLoading}
                              onClick={() =>
                                void handleLoanOfficerAction(selectedLoan, "manager_reject")
                              }
                              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 font-semibold text-rose-200 hover:bg-rose-500/25"
                            >
                              <XCircle className="h-3.5 w-3.5" />
                              Final Reject
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
