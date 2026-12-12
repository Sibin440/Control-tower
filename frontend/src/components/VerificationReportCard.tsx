import {
  AlertTriangle,
  BadgeCheck,
  Calculator,
  CheckCircle2,
  Clock,
  FileCheck2,
  FileWarning,
  ShieldAlert,
  UserCheck,
  XCircle,
} from "lucide-react";
import type { LoanApplication } from "../api/loanService";

function StatusPill({ status }: { status: string }) {
  const map: Record<string, string> = {
    approved: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
    rejected: "border-rose-500/40 bg-rose-500/15 text-rose-300",
    quarantined: "border-rose-500/50 bg-rose-500/20 text-rose-200",
    escalated_to_manager: "border-amber-500/40 bg-amber-500/15 text-amber-300",
    pending_agent_review: "border-sky-500/40 bg-sky-500/15 text-sky-300",
    waiting_approval: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  };
  const cls = map[status] ?? "border-slate-700 bg-slate-800 text-slate-300";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${cls}`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

function ApplicationProgressStepper({ app }: { app: LoanApplication }) {
  const aiDone = Boolean(app.verification_report || app.eligibility_result);
  const agentDone = Boolean(app.agent_decision) || app.status === "approved" || app.status === "rejected";
  const escalated =
    app.status === "escalated_to_manager" ||
    app.agent_decision === "rejected_forwarded" ||
    Boolean(app.manager_decision);
  const finalDone = app.status === "approved" || app.status === "rejected" || app.status === "quarantined";

  const steps = [
    { label: "Submitted", done: true, active: app.status === "submitted" || app.status === "running" },
    { label: "AI & OCR Verification", done: aiDone, active: app.status === "running" },
    {
      label: "Loan Agent Review",
      done: agentDone,
      active: app.status === "pending_agent_review",
    },
    ...(escalated
      ? [
          {
            label: "Manager Audit",
            done: Boolean(app.manager_decision),
            active: app.status === "escalated_to_manager",
          },
        ]
      : []),
    {
      label:
        app.status === "approved"
          ? "Approved"
          : app.status === "rejected" || app.status === "quarantined"
            ? "Rejected"
            : "Final Decision",
      done: finalDone,
      active: false,
    },
  ];

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/70 p-3">
      {steps.map((step, idx) => (
        <div key={step.label} className="flex items-center gap-2">
          <div
            className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium ${
              step.active
                ? "border border-sky-400/50 bg-sky-500/20 text-sky-200"
                : step.done
                  ? "border border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                  : "border border-slate-800 bg-slate-900 text-slate-500"
            }`}
          >
            {step.done ? (
              <CheckCircle2 className="h-3 w-3" />
            ) : (
              <Clock className="h-3 w-3" />
            )}
            <span>{step.label}</span>
          </div>
          {idx < steps.length - 1 && <span className="text-slate-600">→</span>}
        </div>
      ))}
    </div>
  );
}

export function VerificationReportCard({ app }: { app: LoanApplication }) {
  const report = app.verification_report;
  const mismatches = report?.mismatches ?? app.document_verification_result?.mismatches ?? [];
  const missingInfo =
    report?.missing_information ??
    app.document_verification_result?.missing_information ??
    [];
  const policyViolations = report?.policy_violations ?? [];
  const allMet = Boolean(report?.all_requirements_met);

  const fallbackFailedConditions = [
    ...mismatches,
    ...missingInfo,
    ...policyViolations,
  ];
  const isRejectedOrFlagged =
    Boolean(app.rejection_attribution?.is_rejected_or_flagged) ||
    app.status === "rejected" ||
    app.status === "quarantined" ||
    app.status === "escalated_to_manager" ||
    (Boolean(report) && !allMet);

  const attribution = app.rejection_attribution ?? (
    isRejectedOrFlagged
      ? {
          is_rejected_or_flagged: true,
          severity:
            app.status === "quarantined"
              ? "quarantined"
              : app.status === "rejected"
                ? "rejected"
                : app.status === "escalated_to_manager"
                  ? "escalated"
                  : "flagged",
          responsible_agent_id: app.manager_decision === "rejected"
            ? `USR-${app.manager_reviewer || "bank.manager"}`
            : app.agent_decision === "rejected_forwarded"
              ? `USR-${app.agent_reviewer || "loan.agent"}`
              : "AGT-006",
          responsible_agent_name: app.manager_decision === "rejected"
            ? `${app.manager_reviewer || "bank.manager"} (Bank Manager)`
            : app.agent_decision === "rejected_forwarded"
              ? `${app.agent_reviewer || "loan.agent"} (Loan Agent)`
              : "Loan Eligibility Agent",
          stage: "evaluate_eligibility",
          rejection_reason:
            app.manager_notes ||
            app.agent_notes ||
            report?.summary ||
            "Application flagged or rejected due to failed policy/validation conditions.",
          failed_validation_conditions: fallbackFailedConditions,
          remarks:
            app.manager_notes ||
            app.agent_notes ||
            report?.summary ||
            "Review failed validation conditions.",
          flagging_agents: [],
        }
      : null
  );

  const decisionHistory =
    app.decision_history && app.decision_history.length > 0
      ? app.decision_history
      : app.decision_result?.decision_history ?? [];

  return (
    <div className="space-y-4 text-xs" data-testid="verification-report-card">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-bold text-white">
              {app.application_number} — {app.applicant_name}
            </h3>
            <StatusPill status={app.status} />
          </div>
          <p className="mt-0.5 font-mono text-[11px] text-slate-400">
            PAN: {app.masked_pan} | Aadhaar: {app.masked_aadhaar} | Product:{" "}
            {app.loan_type.replace(/_/g, " ")} | Branch: {app.bank_branch}
          </p>
        </div>

        <div className="text-right">
          <p className="text-sm font-bold text-emerald-300">
            INR {app.requested_amount.toLocaleString()} ({app.tenure_months} months)
          </p>
          <p className="text-[11px] text-slate-400">
            Monthly Income: INR {app.monthly_income.toLocaleString()} | EMI: INR{" "}
            {(app.financial_result?.proposed_emi ?? app.proposed_emi).toLocaleString()} | DTI:{" "}
            {app.financial_result?.dti_percent ?? (app.dti_ratio * 100).toFixed(1)}%
          </p>
        </div>
      </div>

      {/* Live Progress Stepper */}
      <ApplicationProgressStepper app={app} />

      {/* Rejection / Flagging Attribution Panel */}
      {attribution && (
        <div
          data-testid="rejection-attribution-panel"
          className="rounded-lg border border-rose-500/40 bg-rose-950/25 p-3.5 text-rose-100"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="flex items-center gap-1.5 text-xs font-bold text-rose-300">
              <ShieldAlert className="h-4 w-4 text-rose-400" />
              {attribution.severity === "rejected"
                ? "Application Rejected — Responsible Agent & Failed Conditions"
                : attribution.severity === "quarantined"
                  ? "Application Quarantined — Responsible Agent & Security Findings"
                  : attribution.severity === "escalated"
                    ? "Escalated to Bank Manager — Responsible Agent & Audit Findings"
                    : "Application Flagged — Responsible Agent & Validation Issues"}
            </p>
            <span className="rounded border border-rose-500/40 bg-rose-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-rose-200">
              {attribution.responsible_agent_name} ({attribution.responsible_agent_id})
            </span>
          </div>

          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            <div>
              <p className="text-[10px] uppercase tracking-wider text-rose-300/80">
                Rejection / Flagging Reason
              </p>
              <p className="mt-0.5 text-rose-100">{attribution.rejection_reason}</p>
            </div>
            <div>
              <p className="text-[10px] uppercase tracking-wider text-rose-300/80">
                Agent Remarks
              </p>
              <p className="mt-0.5 text-rose-100">{attribution.remarks}</p>
            </div>
          </div>

          {attribution.failed_validation_conditions.length > 0 && (
            <div className="mt-2.5 border-t border-rose-500/20 pt-2">
              <p className="text-[10px] uppercase tracking-wider text-rose-300/80">
                Failed Validation Conditions ({attribution.failed_validation_conditions.length})
              </p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px] text-rose-200">
                {attribution.failed_validation_conditions.map((cond, idx) => (
                  <li key={idx}>{cond}</li>
                ))}
              </ul>
            </div>
          )}

          {attribution.flagging_agents && attribution.flagging_agents.length > 1 && (
            <div className="mt-2 border-t border-rose-500/20 pt-2">
              <p className="text-[10px] uppercase tracking-wider text-rose-300/80">
                All Contributing Agents
              </p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {attribution.flagging_agents.map((fa, idx) => (
                  <span
                    key={`${fa.agent_id}-${idx}`}
                    className="rounded border border-rose-500/30 bg-slate-950/60 px-2 py-0.5 text-[10px] text-rose-200"
                  >
                    {fa.agent_name} ({fa.agent_id}) — {fa.outcome}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Overall AI + OCR Verification Verdict Banner */}
      {report && (
        <div
          className={`rounded-lg border p-3 ${
            allMet
              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
              : "border-amber-500/40 bg-amber-500/10 text-amber-200"
          }`}
        >
          <div className="flex items-start gap-2">
            {allMet ? (
              <BadgeCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
            ) : (
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            )}
            <div>
              <p className="font-semibold">
                {allMet
                  ? "AI & OCR Verification Passed — All Documents Match Bank Policy"
                  : "Verification Issues Detected — Escalation to Bank Manager Required"}
              </p>
              <p className="mt-0.5 text-[11px] opacity-90">{report.summary}</p>
              <p className="mt-1 text-[10px] text-slate-400">
                OCR Engines: {(report.ocr_engines || []).join(", ") || "deterministic_ocr"}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Mismatches / Missing Info / Policy Violations */}
      {(mismatches.length > 0 || missingInfo.length > 0 || policyViolations.length > 0) && (
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-rose-500/30 bg-rose-950/20 p-3">
            <p className="flex items-center gap-1.5 font-semibold text-rose-300">
              <FileWarning className="h-3.5 w-3.5" />
              Document Mismatches ({mismatches.length})
            </p>
            {mismatches.length === 0 ? (
              <p className="mt-1 text-slate-400">None detected</p>
            ) : (
              <ul className="mt-1 list-disc space-y-1 pl-4 text-rose-200">
                {mismatches.map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-3">
            <p className="flex items-center gap-1.5 font-semibold text-amber-300">
              <AlertTriangle className="h-3.5 w-3.5" />
              Missing Information ({missingInfo.length})
            </p>
            {missingInfo.length === 0 ? (
              <p className="mt-1 text-slate-400">All required info present</p>
            ) : (
              <ul className="mt-1 list-disc space-y-1 pl-4 text-amber-200">
                {missingInfo.map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-lg border border-orange-500/30 bg-orange-950/20 p-3">
            <p className="flex items-center gap-1.5 font-semibold text-orange-300">
              <ShieldAlert className="h-3.5 w-3.5" />
              Policy Violations ({policyViolations.length})
            </p>
            {policyViolations.length === 0 ? (
              <p className="mt-1 text-slate-400">No policy violations</p>
            ) : (
              <ul className="mt-1 list-disc space-y-1 pl-4 text-orange-200">
                {policyViolations.map((v, i) => (
                  <li key={i}>{v}</li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {/* Per-Document OCR Extraction Table */}
      {report && report.documents && report.documents.length > 0 && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="mb-2 flex items-center gap-1.5 font-semibold text-sky-300">
            <FileCheck2 className="h-3.5 w-3.5" />
            Submitted Document &amp; OCR Verification Matrix
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[11px]">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-1.5 pr-3">Document</th>
                  <th className="py-1.5 pr-3">File</th>
                  <th className="py-1.5 pr-3">OCR Engine</th>
                  <th className="py-1.5 pr-3">Extracted Fields</th>
                  <th className="py-1.5">Status</th>
                </tr>
              </thead>
              <tbody>
                {report.documents.map((doc, idx) => (
                  <tr key={`${doc.doc_type}-${idx}`} className="border-b border-slate-900">
                    <td className="py-2 pr-3 font-medium text-white">{doc.doc_type}</td>
                    <td className="py-2 pr-3 text-slate-300">
                      {doc.filename || (doc.uploaded ? "Declared / Notes" : "Not uploaded")}
                    </td>
                    <td className="py-2 pr-3 font-mono text-slate-400">{doc.ocr_engine}</td>
                    <td className="py-2 pr-3 text-slate-300">
                      {doc.extracted_fields?.applicant_name
                        ? `Name: ${doc.extracted_fields.applicant_name}; `
                        : ""}
                      {doc.extracted_fields?.masked_pan
                        ? `PAN: ${doc.extracted_fields.masked_pan}; `
                        : ""}
                      {doc.extracted_fields?.monthly_income
                        ? `Income: INR ${doc.extracted_fields.monthly_income.toLocaleString()}`
                        : ""}
                      {!doc.extracted_fields?.applicant_name &&
                      !doc.extracted_fields?.masked_pan &&
                      !doc.extracted_fields?.monthly_income
                        ? "—"
                        : ""}
                    </td>
                    <td className="py-2">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          doc.match_status === "matched"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : doc.match_status === "missing"
                              ? "bg-amber-500/15 text-amber-300"
                              : "bg-rose-500/15 text-rose-300"
                        }`}
                      >
                        {doc.match_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Bank Policy & Eligibility Criteria Checklist */}
      {report && report.eligibility_checks && report.eligibility_checks.length > 0 && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="mb-2 flex items-center gap-1.5 font-semibold text-indigo-300">
            <Calculator className="h-3.5 w-3.5" />
            Bank Policy &amp; Eligibility Criteria Check
          </p>
          <div className="grid gap-2 sm:grid-cols-2">
            {report.eligibility_checks.map((chk) => (
              <div
                key={chk.rule}
                className="flex items-start justify-between gap-2 rounded border border-slate-800/80 bg-slate-900/60 px-3 py-2"
              >
                <div>
                  <p className="font-medium text-slate-200">{chk.rule}</p>
                  <p className="text-[11px] text-slate-400">
                    Policy: {chk.policy_limit} | Actual: {chk.actual_value}
                  </p>
                </div>
                {chk.passed ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                ) : (
                  <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Agent & Manager Audit Decisions */}
      {(app.agent_decision || app.manager_decision || app.decision_result?.sanction_reference) && (
        <div className="grid gap-3 sm:grid-cols-2">
          {app.agent_decision && (
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <p className="flex items-center gap-1.5 font-semibold text-sky-300">
                <UserCheck className="h-3.5 w-3.5" />
                Loan Agent Review ({app.agent_reviewer || "loan.agent"})
              </p>
              <p className="mt-1 text-slate-200">
                Decision:{" "}
                <strong className="uppercase">{app.agent_decision.replace(/_/g, " ")}</strong>
              </p>
              {app.agent_notes && (
                <p className="mt-1 text-slate-400">{app.agent_notes}</p>
              )}
            </div>
          )}

          {app.manager_decision && (
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <p className="flex items-center gap-1.5 font-semibold text-emerald-300">
                <BadgeCheck className="h-3.5 w-3.5" />
                Bank Manager Final Audit ({app.manager_reviewer || "bank.manager"})
              </p>
              <p className="mt-1 text-slate-200">
                Final Decision:{" "}
                <strong className="uppercase">{app.manager_decision}</strong>
              </p>
              {app.manager_notes && (
                <p className="mt-1 text-slate-400">{app.manager_notes}</p>
              )}
            </div>
          )}
        </div>
      )}

      {app.decision_result?.sanction_reference && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-emerald-200">
          Sanction Reference:{" "}
          <span className="font-mono font-bold">
            {app.decision_result.sanction_reference}
          </span>
        </div>
      )}

      {/* Complete 6-Agent + Human Decision History */}
      {decisionHistory.length > 0 && (
        <div
          data-testid="decision-history-panel"
          className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"
        >
          <p className="mb-2.5 flex items-center gap-1.5 font-semibold text-sky-300">
            <Clock className="h-3.5 w-3.5" />
            Complete Multi-Agent Decision History ({decisionHistory.length} steps)
          </p>
          <div className="space-y-2">
            {decisionHistory.map((entry) => {
              const outcomeTone =
                entry.outcome === "APPROVED" || entry.outcome === "PASSED"
                  ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                  : entry.outcome === "REJECTED" || entry.outcome === "QUARANTINED"
                    ? "border-rose-500/40 bg-rose-500/15 text-rose-300"
                    : "border-amber-500/40 bg-amber-500/15 text-amber-300";
              return (
                <div
                  key={`${entry.step}-${entry.agent_id}-${entry.stage}`}
                  className="rounded border border-slate-800/80 bg-slate-900/60 p-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-[10px] text-slate-400">
                        #{entry.step}
                      </span>
                      <span className="font-semibold text-white">
                        {entry.agent_name}
                      </span>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                        {entry.agent_id}
                      </span>
                      <span className="text-[10px] text-slate-400">
                        ({entry.stage})
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${outcomeTone}`}
                      >
                        {entry.outcome.replace(/_/g, " ")}
                      </span>
                      <span className="font-mono text-[10px] text-slate-500">
                        {new Date(entry.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-200">{entry.reason}</p>
                  {entry.remarks && entry.remarks !== entry.reason && (
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      Remarks: {entry.remarks}
                    </p>
                  )}
                  {entry.failed_conditions && entry.failed_conditions.length > 0 && (
                    <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[10px] text-rose-300">
                      {entry.failed_conditions.map((fc, i) => (
                        <li key={i}>{fc}</li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
