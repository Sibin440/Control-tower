import { useCallback, useEffect, useState } from "react";
import { Play, UserCheck } from "lucide-react";
import { workflowService } from "../api/workflowService";
import { AgentExecutionDetails } from "../components/AgentExecutionDetails";
import { KYCResults } from "../components/KYCResults";
import type {
  AgentExecutionEvent,
  KYCSubgraphResult,
  MaskedCustomer,
} from "../types/workflows";

export function KYCPage() {
  const [customers, setCustomers] = useState<MaskedCustomer[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState<string>("");
  const [submittedName, setSubmittedName] = useState<string>("");
  const [submittedDob, setSubmittedDob] = useState<string>("");
  const [submittedAadhaar, setSubmittedAadhaar] = useState<string>("");
  const [submittedPan, setSubmittedPan] = useState<string>("");

  const [kycResult, setKycResult] = useState<KYCSubgraphResult | null>(null);
  const [executions, setExecutions] = useState<AgentExecutionEvent[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    try {
      const [custs, execs] = await Promise.all([
        workflowService.listMaskedCustomers(30),
        workflowService.listAgentExecutions(15),
      ]);
      setCustomers(custs);
      setExecutions(execs);
      if (custs.length > 0 && !selectedCustomerId) {
        setSelectedCustomerId(String(custs[0].id));
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load KYC console data"
      );
    }
  }, [selectedCustomerId]);

  useEffect(() => {
    void loadInitial();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleRunKyc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCustomerId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await workflowService.runKycValidation({
        customer_id: Number(selectedCustomerId),
        submitted_name: submittedName || undefined,
        submitted_dob: submittedDob || undefined,
        submitted_aadhaar: submittedAadhaar || undefined,
        submitted_pan: submittedPan || undefined,
      });
      setKycResult(res.kyc_result);
      const execs = await workflowService.listAgentExecutions(15);
      setExecutions(execs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "KYC validation failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <form
        onSubmit={handleRunKyc}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5"
      >
        <div className="flex items-center gap-2">
          <UserCheck className="h-5 w-5 text-emerald-400" />
          <h2 className="text-base font-semibold text-white">
            KYC Validation Subgraph Console
          </h2>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label
              htmlFor="kyc-customer-select"
              className="mb-1 block text-xs font-medium text-slate-300"
            >
              Select Synthetic Customer (Masked)
            </label>
            <select
              id="kyc-customer-select"
              value={selectedCustomerId}
              onChange={(e) => setSelectedCustomerId(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              {customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.customer_code} — {c.full_name} ({c.synthetic_pan}) [
                  {c.kyc_status} / {c.risk_tier}]
                </option>
              ))}
            </select>
          </div>

          <input
            type="text"
            placeholder="Optional Submitted Name (for cross-doc match)"
            value={submittedName}
            onChange={(e) => setSubmittedName(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          <input
            type="text"
            placeholder="Optional Submitted DOB (YYYY-MM-DD)"
            value={submittedDob}
            onChange={(e) => setSubmittedDob(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          <input
            type="text"
            placeholder="Optional Test Aadhaar (12-digit Verhoeff check)"
            value={submittedAadhaar}
            onChange={(e) => setSubmittedAadhaar(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          <input
            type="text"
            placeholder="Optional Test PAN (e.g. TEST-PAN-ABCDE1234F)"
            value={submittedPan}
            onChange={(e) => setSubmittedPan(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={loading || !selectedCustomerId}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {loading ? "Running KYC Subgraph..." : "Run KYC Validation"}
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

      <KYCResults result={kycResult} />
      <AgentExecutionDetails executions={executions} />
    </div>
  );
}
