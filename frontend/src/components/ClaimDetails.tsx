import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import type { ApprovalRecord, WorkflowTask } from "../types/claims";
import { TaskStatus } from "./TaskStatus";

interface ClaimDetailsProps {
  task: WorkflowTask | null;
  pendingApproval: ApprovalRecord | null;
  actionLoading: boolean;
  onApprove: (approvalId: number) => void;
  onReject: (approvalId: number) => void;
}

export function ClaimDetails({
  task,
  pendingApproval,
  actionLoading,
  onApprove,
  onReject,
}: ClaimDetailsProps) {
  if (!task) {
    return (
      <section
        aria-label="Claim Details"
        className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center text-xs text-slate-400"
      >
        Select a workflow task to inspect extracted claim data, Security Shield
        results, policy/KYC/fraud evaluations, and payment status.
      </section>
    );
  }

  const res = task.result ?? {};
  const extracted = res.extracted_claim_data;
  const errors = res.errors ?? [];
  const shieldWarnings = res.shield_result?.warnings ?? [];

  return (
    <section
      aria-label="Claim Details"
      data-testid="claim-details-panel"
      className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-emerald-400" />
            <h3 className="text-base font-semibold text-white">
              Task {task.task_code} — Claim #{task.claim_id ?? "N/A"}
            </h3>
          </div>
          <p className="mt-1 font-mono text-[11px] text-slate-400">
            LangGraph Thread: {task.thread_id}
          </p>
        </div>

        <TaskStatus status={task.status} currentNode={task.current_node} />
      </div>

      {/* Errors & Warnings */}
      {(errors.length > 0 || shieldWarnings.length > 0) && (
        <div className="space-y-2">
          {errors.map((err, i) => (
            <div
              key={`err-${i}`}
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200"
            >
              <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <span>{err}</span>
            </div>
          ))}
          {shieldWarnings.map((warn, i) => (
            <div
              key={`warn-${i}`}
              className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <span>{warn}</span>
            </div>
          ))}
        </div>
      )}

      {/* Pending Human Approval Box */}
      {pendingApproval && pendingApproval.status === "pending" && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-4 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-amber-300">
              Human Approval Required (Approval #{pendingApproval.id})
            </span>
            <span className="font-mono text-amber-200">
              INR {pendingApproval.requested_amount?.toLocaleString() ?? "0"}
            </span>
          </div>
          <p className="mt-1 text-amber-100/90">{pendingApproval.reason}</p>
          <div className="mt-3 flex gap-2">
            <button
              type="button"
              disabled={actionLoading}
              onClick={() => onApprove(pendingApproval.id)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Approve &amp; Execute Simulated Payout
            </button>
            <button
              type="button"
              disabled={actionLoading}
              onClick={() => onReject(pendingApproval.id)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 font-semibold text-rose-200 hover:bg-rose-500/25 disabled:opacity-50"
            >
              <XCircle className="h-3.5 w-3.5" />
              Reject Claim
            </button>
          </div>
        </div>
      )}

      {/* Extracted Claim Data */}
      {extracted && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-xs">
          <div className="mb-2 flex items-center justify-between">
            <h4 className="font-semibold uppercase tracking-wider text-slate-400">
              Extracted Request / Loan Data
            </h4>
            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
              {extracted.extraction_source}
            </span>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <div>
              <span className="text-slate-400">Bank / Institution:</span>{" "}
              <span className="text-slate-100">{extracted.hospital}</span>
            </div>
            <div>
              <span className="text-slate-400">Loan / Ref Number:</span>{" "}
              <span className="font-mono text-slate-100">
                {extracted.bill_number}
              </span>
            </div>
            <div>
              <span className="text-slate-400">Amount:</span>{" "}
              <span className="font-semibold text-emerald-300">
                INR {Number(extracted.amount ?? 0).toLocaleString()}
              </span>
            </div>
            <div>
              <span className="text-slate-400">Application Date:</span>{" "}
              <span className="text-slate-100">{extracted.date}</span>
            </div>
            <div>
              <span className="text-slate-400">Facility / Policy ID:</span>{" "}
              <span className="font-mono text-slate-100">
                {String(extracted.policy_id)}
              </span>
            </div>
            <div className="sm:col-span-2">
              <span className="text-slate-400">Loan / Request Details:</span>{" "}
              <span className="text-slate-200">{extracted.claim_details}</span>
            </div>
          </div>
        </div>
      )}

      {/* Stage Check Results */}
      <div className="grid gap-3 text-xs sm:grid-cols-2">
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="font-semibold text-slate-300">Security Shield</p>
          <p className="mt-1 text-slate-400">
            {res.shield_result
              ? res.shield_result.blocked
                ? `Blocked (${res.shield_result.risk_level})`
                : `Safe (${res.shield_result.risk_level})`
              : "Pending"}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="font-semibold text-slate-300">Policy Check</p>
          <p className="mt-1 text-slate-400">
            {res.policy_result?.reason ?? "Pending"}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="font-semibold text-slate-300">KYC (Masked)</p>
          <p className="mt-1 text-slate-400">
            {res.kyc_result?.reason ?? "Skipped or Pending"}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="font-semibold text-slate-300">Fraud Check</p>
          <p className="mt-1 text-slate-400">
            {res.fraud_result
              ? res.fraud_result.fraud_alert
                ? `Alert Raised (score: ${res.fraud_result.fraud_score})`
                : `Clear (score: ${res.fraud_result.fraud_score})`
              : "Skipped or Pending"}
          </p>
        </div>
      </div>

      {/* Decision & Simulated Payment */}
      {(res.decision_draft || res.payment_request) && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs">
          <h4 className="flex items-center gap-1.5 font-semibold text-slate-200">
            <ShieldAlert className="h-3.5 w-3.5 text-indigo-400" />
            Decision &amp; Simulated Payment
          </h4>
          {res.decision_draft && (
            <p className="mt-1 text-slate-300">
              Outcome: <strong className="text-white">{res.decision_draft.outcome}</strong>{" "}
              | Payable: INR{" "}
              {Number(res.decision_draft.payable_amount ?? 0).toLocaleString()}
            </p>
          )}
          {res.payment_request?.tx_reference && (
            <p className="mt-1 font-mono text-emerald-300">
              Simulated Tx Reference: {res.payment_request.tx_reference}
            </p>
          )}
          {res.audit_event_ids && res.audit_event_ids.length > 0 && (
            <p className="mt-1.5 text-[11px] text-slate-400">
              Audit Event IDs: {res.audit_event_ids.join(", ")}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
