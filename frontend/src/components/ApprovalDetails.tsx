import { AlertTriangle, FileText, History, ShieldAlert } from "lucide-react";
import type { ApprovalDetail } from "../types/approvals";
import { ApprovalActions } from "./ApprovalActions";
import { TaskStatus } from "./TaskStatus";

interface ApprovalDetailsProps {
  detail: ApprovalDetail | null;
  loading: boolean;
  actionLoading: boolean;
  onApprove: (approvalId: number, note: string) => Promise<void>;
  onReject: (approvalId: number, note: string) => Promise<void>;
  onCancel: (approvalId: number, note: string) => Promise<void>;
}

export function ApprovalDetails({
  detail,
  loading,
  actionLoading,
  onApprove,
  onReject,
  onCancel,
}: ApprovalDetailsProps) {
  if (loading && !detail) {
    return (
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-xs text-slate-400">
        Loading approval dossier...
      </section>
    );
  }

  if (!detail) {
    return (
      <section className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center text-xs text-slate-400">
        Select an approval item to inspect claim details, risk evaluations,
        approval history, and take action.
      </section>
    );
  }

  const { approval, task, claim, risk_results: risk, history } = detail;

  return (
    <section
      aria-label="Approval Details"
      data-testid="approval-details-panel"
      className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5"
    >
      {/* Top summary */}
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-400" />
            <h3 className="text-base font-semibold text-white">
              Approval #{approval.id} — {claim?.claim_number ?? `Task #${task.id}`}
            </h3>
          </div>
          <p className="mt-1 font-mono text-[11px] text-slate-400">
            Task: {task.task_code} | Thread: {approval.thread_id}
          </p>
        </div>

        <div className="text-right">
          <p className="text-lg font-bold text-amber-300">
            INR {(approval.requested_amount ?? 0).toLocaleString()}
          </p>
          <TaskStatus status={task.status} currentNode={task.current_node} />
        </div>
      </div>

      {/* Approval Reason */}
      <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-3.5 text-xs">
        <p className="font-semibold text-amber-300">Approval Requirement Reason</p>
        <p className="mt-1 text-amber-100/90">{approval.reason}</p>
        {approval.officer_id && (
          <p className="mt-1.5 text-[11px] text-slate-300">
            Decided by: <strong>{approval.officer_id}</strong> ({approval.status})
            {approval.reviewer_note ? ` — "${approval.reviewer_note}"` : ""}
          </p>
        )}
      </div>

      {/* Claim Details */}
      {claim && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-xs">
          <h4 className="mb-2 flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
            <FileText className="h-3.5 w-3.5 text-emerald-400" />
            Banking / Loan Request Details
          </h4>
          <div className="grid gap-2 sm:grid-cols-2">
            <div>
              <span className="text-slate-400">Request / Claim Number:</span>{" "}
              <span className="font-mono text-slate-100">{claim.claim_number}</span>
            </div>
            <div>
              <span className="text-slate-400">Bank / Institution:</span>{" "}
              <span className="text-slate-100">{claim.provider_name}</span>
            </div>
            <div>
              <span className="text-slate-400">Loan / Reference No:</span>{" "}
              <span className="font-mono text-slate-100">{claim.invoice_number}</span>
            </div>
            <div>
              <span className="text-slate-400">Incident Date:</span>{" "}
              <span className="text-slate-100">{claim.incident_date}</span>
            </div>
            <div className="sm:col-span-2">
              <span className="text-slate-400">Description:</span>{" "}
              <span className="text-slate-200">{claim.description}</span>
            </div>
          </div>
        </div>
      )}

      {/* Risk Results */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-xs">
        <h4 className="mb-2 flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
          <AlertTriangle className="h-3.5 w-3.5 text-sky-400" />
          Risk &amp; Governance Check Results
        </h4>
        <div className="grid gap-2.5 sm:grid-cols-2">
          <div className="rounded border border-slate-800 bg-slate-900/60 p-2.5">
            <p className="font-semibold text-slate-300">Security Shield</p>
            <p className="mt-0.5 text-slate-400">
              {risk.shield_result
                ? risk.shield_result.blocked
                  ? `Blocked (${risk.shield_result.risk_level})`
                  : `Safe (${risk.shield_result.risk_level})`
                : "Not recorded"}
            </p>
          </div>
          <div className="rounded border border-slate-800 bg-slate-900/60 p-2.5">
            <p className="font-semibold text-slate-300">Policy Evaluation</p>
            <p className="mt-0.5 text-slate-400">
              {risk.policy_result?.reason ?? "Not recorded"}
            </p>
          </div>
          <div className="rounded border border-slate-800 bg-slate-900/60 p-2.5">
            <p className="font-semibold text-slate-300">KYC Screening (Masked)</p>
            <p className="mt-0.5 text-slate-400">
              {risk.kyc_result?.reason ?? "Not recorded"}
            </p>
          </div>
          <div className="rounded border border-slate-800 bg-slate-900/60 p-2.5">
            <p className="font-semibold text-slate-300">Fraud Signals</p>
            <p className="mt-0.5 text-slate-400">
              {risk.fraud_result
                ? risk.fraud_result.fraud_alert
                  ? `Alert (score ${risk.fraud_result.fraud_score}): ${(risk.fraud_result.signals ?? []).join(", ") || "flagged"}`
                  : `Clear (score ${risk.fraud_result.fraud_score})`
                : "Skipped / Clear"}
            </p>
          </div>
        </div>
      </div>

      {/* Officer Decision Controls */}
      <ApprovalActions
        approvalId={approval.id}
        status={approval.status}
        loading={actionLoading}
        onApprove={onApprove}
        onReject={onReject}
        onCancel={onCancel}
      />

      {/* Durable Approval History */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-xs">
        <h4 className="mb-2 flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
          <History className="h-3.5 w-3.5 text-indigo-400" />
          Durable Approval History ({history.length})
        </h4>
        {history.length === 0 ? (
          <p className="text-slate-500">No history entries recorded yet.</p>
        ) : (
          <ul className="space-y-2">
            {history.map((item) => (
              <li
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-800/80 bg-slate-900/60 px-3 py-2"
              >
                <div>
                  <span className="font-semibold uppercase text-slate-200">
                    {item.decision}
                  </span>{" "}
                  <span className="text-slate-400">
                    by {item.officer_id} ({item.officer_role})
                  </span>
                  {item.note && (
                    <p className="mt-0.5 text-slate-400">{item.note}</p>
                  )}
                </div>
                <span className="font-mono text-[10px] text-slate-500">
                  {new Date(item.created_at).toLocaleString()}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
