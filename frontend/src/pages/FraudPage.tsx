import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Play } from "lucide-react";
import { claimsService } from "../api/claimsService";
import { workflowService } from "../api/workflowService";
import { AgentExecutionDetails } from "../components/AgentExecutionDetails";
import { FraudResults } from "../components/FraudResults";
import type { ClaimRecord } from "../types/claims";
import type {
  AgentExecutionEvent,
  FraudSubgraphResult,
} from "../types/workflows";

export function FraudPage() {
  const [claims, setClaims] = useState<ClaimRecord[]>([]);
  const [selectedClaimId, setSelectedClaimId] = useState<string>("");
  const [fraudResult, setFraudResult] = useState<FraudSubgraphResult | null>(
    null
  );
  const [executions, setExecutions] = useState<AgentExecutionEvent[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    try {
      const [claimRows, execs] = await Promise.all([
        claimsService.listClaims(50),
        workflowService.listAgentExecutions(15),
      ]);
      setClaims(claimRows);
      setExecutions(execs);
      if (claimRows.length > 0 && !selectedClaimId) {
        setSelectedClaimId(String(claimRows[0].id));
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load Fraud console data"
      );
    }
  }, [selectedClaimId]);

  useEffect(() => {
    void loadInitial();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleRunFraud = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedClaimId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await workflowService.runFraudCheck(Number(selectedClaimId));
      setFraudResult(res.fraud_result);
      const execs = await workflowService.listAgentExecutions(15);
      setExecutions(execs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Fraud check failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <form
        onSubmit={handleRunFraud}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5"
      >
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-5 w-5 text-amber-400" />
          <h2 className="text-base font-semibold text-white">
            Fraud Check Subgraph Console (Summary-Only Isolation)
          </h2>
        </div>

        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[260px] flex-1">
            <label
              htmlFor="fraud-claim-select"
              className="mb-1 block text-xs font-medium text-slate-300"
            >
              Select Synthetic Claim Summary
            </label>
            <select
              id="fraud-claim-select"
              value={selectedClaimId}
              onChange={(e) => setSelectedClaimId(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              {claims.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.claim_number} — Invoice {c.invoice_number} (INR{" "}
                  {c.claimed_amount.toLocaleString()})
                  {c.is_duplicate ? " [Duplicate]" : ""}
                </option>
              ))}
            </select>
          </div>

          <button
            type="submit"
            disabled={loading || !selectedClaimId}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {loading ? "Checking Fraud..." : "Run Fraud Check"}
          </button>
        </div>
      </form>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200"
        >
          {error}
        </div>
      )}

      <FraudResults result={fraudResult} />
      <AgentExecutionDetails executions={executions} />
    </div>
  );
}
