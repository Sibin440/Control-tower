import { CheckCircle2, RefreshCw, ShieldAlert } from "lucide-react";
import type { AuditVerificationResult } from "../types/audit";

interface AuditVerificationProps {
  verification: AuditVerificationResult | null;
  verifying: boolean;
  onVerify: () => void;
}

export function AuditVerification({
  verification,
  verifying,
  onVerify,
}: AuditVerificationProps) {
  const isValid = verification?.valid ?? false;

  return (
    <section
      aria-label="Hash Chain Verification"
      data-testid="audit-verification-panel"
      className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-4 text-xs"
    >
      <div className="flex items-center gap-3">
        {isValid ? (
          <CheckCircle2 className="h-6 w-6 text-emerald-400" />
        ) : (
          <ShieldAlert className="h-6 w-6 text-rose-400" />
        )}
        <div>
          <p className="text-sm font-semibold text-white">
            SHA-256 Black Box Hash Chain:{" "}
            <span className={isValid ? "text-emerald-300" : "text-rose-300"}>
              {verification
                ? isValid
                  ? "INTACT & VERIFIED"
                  : `TAMPER DETECTED (${verification.tamper_type})`
                : "Pending Verification"}
            </span>
          </p>
          <p className="mt-0.5 text-slate-400">
            {verification
              ? verification.valid
                ? `Verified ${verification.records_checked} sequential hash-linked audit record(s).`
                : verification.failure_reason ??
                  `Broken at sequence #${verification.broken_sequence_no}`
              : "Run cryptographic verification across all audit records."}
          </p>
        </div>
      </div>

      <button
        type="button"
        onClick={onVerify}
        disabled={verifying}
        className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 font-semibold text-emerald-300 hover:bg-emerald-500/25 disabled:opacity-50"
      >
        <RefreshCw className={`h-3.5 w-3.5 ${verifying ? "animate-spin" : ""}`} />
        {verifying ? "Verifying..." : "Verify Hash Chain"}
      </button>
    </section>
  );
}
