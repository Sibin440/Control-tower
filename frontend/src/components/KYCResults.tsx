import { CheckCircle2, Lock, UserCheck, XCircle } from "lucide-react";
import type { KYCSubgraphResult } from "../types/workflows";
import { RiskBadge } from "./RiskBadge";

interface KYCResultsProps {
  result: KYCSubgraphResult | null;
}

export function KYCResults({ result }: KYCResultsProps) {
  if (!result) {
    return (
      <section className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-400">
        Run a KYC LangGraph validation to inspect masked identifiers, checksum
        checks, and watchlist risk assessment.
      </section>
    );
  }

  const checks = [
    { label: "Aadhaar Checksum", passed: result.aadhaar_valid },
    { label: "PAN Format", passed: result.pan_valid },
    { label: "Name Match", passed: result.name_match },
    { label: "DOB Match", passed: result.dob_match },
    { label: "Watchlist Clear", passed: !result.watchlist_hit },
  ];

  return (
    <section
      aria-label="KYC Validation Results"
      data-testid="kyc-results-panel"
      className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div className="flex items-center gap-2">
          <UserCheck className="h-4 w-4 text-emerald-400" />
          <h3 className="text-sm font-semibold text-white">
            KYC Validation — Customer #{result.customer_id}
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <RiskBadge level={result.risk_level} />
          {result.requires_human_review && (
            <span className="rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-amber-300">
              Human Review Required
            </span>
          )}
        </div>
      </div>

      {/* Masked Customer Snapshot */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5">
        <p className="mb-2 flex items-center gap-1.5 font-semibold text-slate-300">
          <Lock className="h-3.5 w-3.5 text-sky-400" />
          Masked Customer Identifiers (Checkpoint-Protected)
        </p>
        <div className="grid gap-2 sm:grid-cols-2">
          <div>
            <span className="text-slate-400">Customer:</span>{" "}
            <span className="text-slate-100">
              {result.masked_customer.full_name ?? "Masked"}
            </span>
          </div>
          <div>
            <span className="text-slate-400">Aadhaar:</span>{" "}
            <span className="font-mono text-sky-300">
              {result.masked_customer.synthetic_aadhaar ?? "MASKED"}
            </span>
          </div>
          <div>
            <span className="text-slate-400">PAN:</span>{" "}
            <span className="font-mono text-sky-300">
              {result.masked_customer.synthetic_pan ?? "MASKED"}
            </span>
          </div>
          <div>
            <span className="text-slate-400">Email:</span>{" "}
            <span className="font-mono text-slate-300">
              {result.masked_customer.email ?? "MASKED"}
            </span>
          </div>
        </div>
      </div>

      {/* Deterministic Check Grid */}
      <div className="grid gap-2 sm:grid-cols-3">
        {checks.map((chk) => (
          <div
            key={chk.label}
            className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2"
          >
            <span className="text-slate-300">{chk.label}</span>
            {chk.passed ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            ) : (
              <XCircle className="h-4 w-4 text-rose-400" />
            )}
          </div>
        ))}
      </div>

      {/* Reasons & Explanation */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5">
        <p className="font-semibold text-slate-300">Reasons &amp; Assessment</p>
        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-slate-300">
          {result.reasons.map((r, i) => (
            <li key={i}>{r}</li>
          ))}
        </ul>
        {result.explanation && (
          <p className="mt-2 border-t border-slate-800 pt-2 text-slate-400">
            {result.explanation}
          </p>
        )}
      </div>
    </section>
  );
}
