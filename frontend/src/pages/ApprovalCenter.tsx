import { useCallback, useEffect, useState } from "react";
import { CheckSquare, RefreshCw, ShieldCheck, XCircle } from "lucide-react";
import { approvalService } from "../api/approvalService";
import { ApprovalDetails } from "../components/ApprovalDetails";
import type {
  ApprovalDetail,
  EnrichedApproval,
  OperatorProfile,
} from "../types/approvals";

export function ApprovalCenter() {
  const [approvals, setApprovals] = useState<EnrichedApproval[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<ApprovalDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("pending");

  const [operators, setOperators] = useState<OperatorProfile[]>([]);
  const [activeOperator, setActiveOperator] = useState<string>("control.admin");

  const [loading, setLoading] = useState<boolean>(true);
  const [detailLoading, setDetailLoading] = useState<boolean>(false);
  const [actionLoading, setActionLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadApprovals = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await approvalService.listApprovals(statusFilter);
      setApprovals(items);
      if (items.length > 0 && !items.some((a) => a.id === selectedId)) {
        const firstId = items[0].id;
        setSelectedId(firstId);
        const initialDetail = await approvalService.getApprovalDetail(firstId);
        setDetail(initialDetail);
      } else if (items.length === 0) {
        setSelectedId(null);
        setDetail(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load approvals");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, selectedId]);

  const loadDetail = useCallback(async (id: number) => {
    setDetailLoading(true);
    try {
      const data = await approvalService.getApprovalDetail(id);
      setDetail(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load approval details"
      );
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      try {
        const ops = await approvalService.listOperators();
        setOperators(ops);
        const defaultOp =
          ops.find((o) => o.username === "control.admin")?.username ??
          ops[0]?.username;
        if (defaultOp) {
          setActiveOperator(defaultOp);
          await approvalService.authenticateOperator(defaultOp);
        }
      } catch {
        // Non-fatal if operator list fails during unit test without auth mock
      }
    })();
  }, []);

  useEffect(() => {
    void loadApprovals();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter]);

  useEffect(() => {
    if (selectedId !== null) {
      void loadDetail(selectedId);
    }
  }, [selectedId, loadDetail]);

  // Poll selected approval if its workflow task is still running
  useEffect(() => {
    if (!detail || detail.task.status !== "running") return;
    const timer = setInterval(() => {
      if (selectedId !== null) {
        void loadDetail(selectedId);
      }
      void loadApprovals();
    }, 2000);
    return () => clearInterval(timer);
  }, [detail, selectedId, loadDetail, loadApprovals]);

  const handleOperatorChange = async (username: string) => {
    setActiveOperator(username);
    setError(null);
    try {
      await approvalService.authenticateOperator(username);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Operator sign-in failed");
    }
  };

  const runDecision = async (
    kind: "approve" | "reject" | "cancel",
    approvalId: number,
    note: string
  ) => {
    setActionLoading(true);
    setError(null);
    setFeedback(null);
    try {
      const payload = { reviewer_username: activeOperator, note };
      const res =
        kind === "approve"
          ? await approvalService.approve(approvalId, payload)
          : kind === "reject"
            ? await approvalService.reject(approvalId, payload)
            : await approvalService.cancel(approvalId, payload);

      setFeedback(`${res.message} Task status: ${res.task.status}.`);
      await Promise.all([loadApprovals(), loadDetail(approvalId)]);
    } catch (err: unknown) {
      const axiosMsg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? (err instanceof Error ? err.message : "Action failed");
      setError(axiosMsg);
    } finally {
      setActionLoading(false);
    }
  };

  const currentOpObj = operators.find((o) => o.username === activeOperator);

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <CheckSquare className="h-5 w-5 text-amber-400" />
            Human Approval Center
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Review paused LangGraph interrupts, validate officer authority, and
            resume threads idempotently
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {operators.length > 0 && (
            <div className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              <label htmlFor="operator-select" className="text-slate-400">
                Acting Officer:
              </label>
              <select
                id="operator-select"
                value={activeOperator}
                onChange={(e) => void handleOperatorChange(e.target.value)}
                className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-slate-100"
              >
                {operators.map((op) => (
                  <option key={op.username} value={op.username}>
                    {op.username} ({op.role})
                    {op.can_approve ? "" : " [Read-Only]"}
                  </option>
                ))}
              </select>
            </div>
          )}

          <select
            aria-label="Filter approvals by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          >
            <option value="pending">Pending Approvals</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="cancelled">Cancelled</option>
            <option value="all">All</option>
          </select>

          <button
            type="button"
            onClick={() => void loadApprovals()}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs text-slate-200 hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {currentOpObj && !currentOpObj.can_approve && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-xs text-amber-200">
          Signed in as <strong>{currentOpObj.username}</strong> (role:{" "}
          <code>{currentOpObj.role}</code>). Backend Checkpoint &amp; Operator Auth
          will block approval actions for this role.
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200"
        >
          <XCircle className="h-4 w-4 shrink-0 text-rose-400" />
          {error}
        </div>
      )}

      {feedback && (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200"
        >
          {feedback}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-2.5 lg:col-span-2">
          {loading ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-center text-xs text-slate-400">
              Loading approval queue...
            </div>
          ) : approvals.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-400">
              No {statusFilter === "all" ? "" : statusFilter} approvals found.
            </div>
          ) : (
            approvals.map((item) => {
              const isSelected = selectedId === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setSelectedId(item.id)}
                  className={`w-full rounded-xl border p-4 text-left transition ${
                    isSelected
                      ? "border-amber-500/60 bg-amber-950/20"
                      : "border-slate-800 bg-slate-900/70 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-white">
                      Approval #{item.id} — {item.claim_number ?? `Task #${item.task_id}`}
                    </span>
                    <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-200">
                      {item.status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs font-semibold text-amber-300">
                    INR {(item.requested_amount ?? 0).toLocaleString()}
                  </p>
                  <p className="mt-1 line-clamp-2 text-[11px] text-slate-400">
                    {item.reason}
                  </p>
                </button>
              );
            })
          )}
        </div>

        <div className="lg:col-span-3">
          <ApprovalDetails
            detail={detail}
            loading={detailLoading}
            actionLoading={actionLoading}
            onApprove={(id, note) => runDecision("approve", id, note)}
            onReject={(id, note) => runDecision("reject", id, note)}
            onCancel={(id, note) => runDecision("cancel", id, note)}
          />
        </div>
      </div>
    </div>
  );
}
