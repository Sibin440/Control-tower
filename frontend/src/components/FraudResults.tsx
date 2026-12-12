import { AlertTriangle, ShieldCheck } from "lucide-react";
import type { FraudSubgraphResult } from "../types/workflows";
import { RiskBadge } from "./RiskBadge";

interface FraudResultsProps {
  result: FraudSubgraphResult | null;
}

export function FraudResults({ result }: FraudResultsProps) {
  if (!result) {
    return (
      <section className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-400">
        Run a Fraud Check LangGraph workflow to inspect duplicate bills, repeated
        claims, outlier amounts, and alert flags (summary-only, zero customer PII).
      </section>
    );
  }

  return (
    <section
      aria-label="Fraud Detection Results"
      data-testid="fraud-results-panel"
      className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div className="flex items-center gap-2">
          {result.fraud_alert ? (
            <AlertTriangle className="h-4 w-4 text-rose-400" />
          ) : (
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
          )}
          <h3 className="text-sm font-semibold text-white">
            Fraud Analysis — Claim #{result.claim_id}
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <RiskBadge level={result.risk_level} />
          <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200">
            score: {result.fraud_score.toFixed(2)}
          </span>
        </div>
      </div>

      <div className="grid gap-2.5 sm:grid-cols-3">
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="text-slate-400">Duplicate Bill</p>
          <p
            className={`mt-1 font-semibold ${
              result.duplicate_bill_detected ? "text-rose-300" : "text-emerald-300"
            }`}
          >
            {result.duplicate_bill_detected ? "Detected" : "Clear"}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="text-slate-400">Repeated Claims</p>
          <p
            className={`mt-1 font-semibold ${
              result.repeated_claims_count > 0 ? "text-amber-300" : "text-emerald-300"
            }`}
          >
            {result.repeated_claims_count} match(es)
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="text-slate-400">Amount Outlier</p>
          <p
            className={`mt-1 font-semibold ${
              result.amount_outlier ? "text-rose-300" : "text-emerald-300"
            }`}
          >
            {result.amount_outlier ? "Flagged" : "Within Range"}
          </p>
        </div>
      </div>

      {result.signals.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {result.signals.map((sig) => (
            <span
              key={sig}
              className="rounded border border-rose-500/40 bg-rose-500/10 px-2 py-0.5 font-mono text-[11px] text-rose-200"
            >
              {sig}
            </span>
          ))}
          {result.alert_id && (
            <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[11px] text-amber-200">
              Alert: {result.alert_id}
            </span>
          )}
        </div>
      )}

      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5">
        <p className="font-semibold text-slate-300">Fraud Findings</p>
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
