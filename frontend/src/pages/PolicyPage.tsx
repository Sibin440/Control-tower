import { useCallback, useEffect, useState } from "react";
import { Lock, Save, ShieldCheck } from "lucide-react";
import { policyService, type PolicyConfig } from "../api/policyService";
import { ConfirmDialog } from "../components/common/ConfirmDialog";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { useAuth } from "../context/AuthContext";

export function PolicyPage() {
  const { user } = useAuth();
  const isAdmin = Boolean(user?.is_admin || user?.role === "admin");

  const [policy, setPolicy] = useState<PolicyConfig | null>(null);
  const [autoLimit, setAutoLimit] = useState<string>("25000");
  const [hardLimit, setHardLimit] = useState<string>("500000");
  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [confirmOpen, setConfirmOpen] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadPolicy = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await policyService.getPolicy();
      setPolicy(data);
      setAutoLimit(String(data.payment_limits.auto_approve_max_amount));
      setHardLimit(String(data.payment_limits.hard_max_amount));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load policy");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPolicy();
  }, [loadPolicy]);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setConfirmOpen(true);
  };

  const executeSave = async () => {
    setConfirmOpen(false);
    setSaving(true);
    setError(null);
    setFeedback(null);
    try {
      const updated = await policyService.updatePolicy({
        auto_approve_max_amount: Number(autoLimit),
        hard_max_amount: Number(hardLimit),
        payment_above_amount: Number(autoLimit),
      });
      setPolicy(updated);
      setFeedback("Policy thresholds updated and reloaded in Checkpoint.");
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ??
        (err instanceof Error ? err.message : "Failed to update policy");
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h2 className="flex items-center gap-2 text-xl font-bold text-white">
          <ShieldCheck className="h-5 w-5 text-emerald-400" />
          Governance Policy Management (policy.yaml)
        </h2>
        <p className="mt-0.5 text-xs text-slate-400">
          Deterministic YAML rules enforced by the Checkpoint (editing
          restricted to administrators)
        </p>
      </div>

      {error && <ErrorBanner message={error} />}
      {feedback && (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200"
        >
          {feedback}
        </div>
      )}

      {loading && !policy ? (
        <LoadingSkeleton rows={5} />
      ) : (
        policy && (
          <div className="space-y-6 text-xs">
            {/* Payment Limits Form */}
            <form
              onSubmit={handleSave}
              className="rounded-xl border border-slate-800 bg-slate-900/80 p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                <h3 className="text-sm font-semibold text-white">
                  Payment Limits &amp; Human Approval Thresholds (
                  {policy.payment_limits.currency})
                </h3>
                {!isAdmin && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
                    <Lock className="h-3 w-3" />
                    Read-Only (Admin Required to Edit)
                  </span>
                )}
              </div>

              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="auto-limit-input"
                    className="mb-1 block text-slate-300"
                  >
                    Auto-Approve Maximum Amount
                  </label>
                  <input
                    id="auto-limit-input"
                    type="number"
                    disabled={!isAdmin || saving}
                    value={autoLimit}
                    onChange={(e) => setAutoLimit(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 disabled:opacity-60"
                  />
                </div>
                <div>
                  <label
                    htmlFor="hard-limit-input"
                    className="mb-1 block text-slate-300"
                  >
                    Hard Maximum Payout Limit
                  </label>
                  <input
                    id="hard-limit-input"
                    type="number"
                    disabled={!isAdmin || saving}
                    value={hardLimit}
                    onChange={(e) => setHardLimit(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 disabled:opacity-60"
                  />
                </div>
              </div>

              {isAdmin && (
                <div className="mt-4 flex justify-end">
                  <button
                    type="submit"
                    disabled={saving}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                  >
                    <Save className="h-3.5 w-3.5" />
                    {saving ? "Saving..." : "Save Policy Limits"}
                  </button>
                </div>
              )}
            </form>

            {/* Agent Permissions Table */}
            <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-5">
              <h3 className="mb-3 text-sm font-semibold text-white">
                Agent Tool Permissions &amp; Denials
              </h3>
              <div className="grid gap-3 md:grid-cols-3">
                {Object.entries(policy.agent_permissions).map(
                  ([agentName, perm]) => (
                    <div
                      key={agentName}
                      className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5"
                    >
                      <p className="font-semibold text-white">{agentName}</p>
                      <p className="mt-2 text-[11px] font-medium text-emerald-300">
                        Allowed Tools:
                      </p>
                      <p className="mt-0.5 font-mono text-[10px] text-slate-300">
                        {perm.allowed_tools.join(", ")}
                      </p>
                      <p className="mt-2 text-[11px] font-medium text-rose-300">
                        Denied Tools:
                      </p>
                      <p className="mt-0.5 font-mono text-[10px] text-slate-400">
                        {perm.denied_tools.join(", ")}
                      </p>
                    </div>
                  )
                )}
              </div>
            </div>
          </div>
        )
      )}

      <ConfirmDialog
        open={confirmOpen}
        title="Confirm Policy Threshold Update"
        message={`Update Checkpoint auto-approve threshold to INR ${autoLimit} and hard max payout to INR ${hardLimit}?`}
        confirmLabel="Apply Policy Change"
        onConfirm={() => void executeSave()}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
