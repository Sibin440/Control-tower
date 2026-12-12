import { useCallback, useEffect, useState } from "react";
import { Brain, RefreshCw } from "lucide-react";
import { memoryService } from "../api/memoryService";
import { MemoryAccessHistory } from "../components/MemoryAccessHistory";
import { MemoryDetails } from "../components/MemoryDetails";
import type { MemoryAccessEvent, MemoryRecord } from "../types/memory";

const NAMESPACE_PROFILES = [
  { owner_id: "claims.analyst", team: "Claims Team" },
  { owner_id: "kyc.officer", team: "Onboarding Team" },
  { owner_id: "fraud.reviewer", team: "Fraud Team" },
  { owner_id: "control.admin", team: "Control Tower" },
];

export function MemoryMonitor() {
  const [profileIdx, setProfileIdx] = useState<number>(0);
  const [records, setRecords] = useState<MemoryRecord[]>([]);
  const [selected, setSelected] = useState<MemoryRecord | null>(null);
  const [history, setHistory] = useState<MemoryAccessEvent[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [expiring, setExpiring] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const activeProfile = NAMESPACE_PROFILES[profileIdx];

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [memRows, histRows] = await Promise.all([
        memoryService.listMemory(activeProfile.owner_id, activeProfile.team),
        memoryService.listAccessHistory(30),
      ]);
      setRecords(memRows);
      setHistory(histRows);
      setSelected(memRows.length > 0 ? memRows[0] : null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load Memory Monitor"
      );
    } finally {
      setLoading(false);
    }
  }, [activeProfile.owner_id, activeProfile.team]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleExpire = async (memoryId: string) => {
    setExpiring(true);
    setError(null);
    try {
      await memoryService.expireMemory(
        memoryId,
        activeProfile.owner_id,
        activeProfile.team
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to expire memory");
    } finally {
      setExpiring(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <Brain className="h-5 w-5 text-emerald-400" />
            Long-Term Memory Monitor
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Namespace-isolated LangGraph Store (separate from workflow thread
            Checkpointer)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Authorized Namespace Profile"
            value={profileIdx}
            onChange={(e) => setProfileIdx(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          >
            {NAMESPACE_PROFILES.map((p, idx) => (
              <option key={p.owner_id} value={idx}>
                {p.owner_id} — {p.team}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => void loadData()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs text-slate-200 hover:bg-slate-700"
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

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-2.5 lg:col-span-2">
          {loading ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-center text-xs text-slate-400">
              Loading authorized namespace records...
            </div>
          ) : records.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-400">
              No active memory records in namespace{" "}
              <span className="font-mono text-slate-300">
                {activeProfile.owner_id} / {activeProfile.team}
              </span>
              .
            </div>
          ) : (
            records.map((rec) => (
              <button
                key={rec.memory_id}
                type="button"
                onClick={() => setSelected(rec)}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  selected?.memory_id === rec.memory_id
                    ? "border-emerald-500/60 bg-emerald-950/20"
                    : "border-slate-800 bg-slate-900/70 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white">
                    {rec.key}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-slate-300">
                    {rec.sensitivity}
                  </span>
                </div>
                <p className="mt-1 truncate font-mono text-[11px] text-slate-400">
                  {rec.namespace}
                </p>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-3">
          <MemoryDetails
            record={selected}
            expiring={expiring}
            onExpire={(id) => void handleExpire(id)}
          />
        </div>
      </div>

      <MemoryAccessHistory events={history} />
    </div>
  );
}
