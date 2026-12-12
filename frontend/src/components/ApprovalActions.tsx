import { useState } from "react";
import { Ban, CheckCircle2, MessageSquare, XCircle } from "lucide-react";

interface ApprovalActionsProps {
  approvalId: number;
  status: string;
  loading: boolean;
  onApprove: (approvalId: number, note: string) => Promise<void>;
  onReject: (approvalId: number, note: string) => Promise<void>;
  onCancel: (approvalId: number, note: string) => Promise<void>;
}

export function ApprovalActions({
  approvalId,
  status,
  loading,
  onApprove,
  onReject,
  onCancel,
}: ApprovalActionsProps) {
  const [comment, setComment] = useState<string>("");
  const isPending = status === "pending";

  const handleAction = async (
    handler: (id: number, note: string) => Promise<void>
  ) => {
    await handler(approvalId, comment);
    setComment("");
  };

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-xs">
      <label
        htmlFor={`officer-comment-${approvalId}`}
        className="mb-1.5 flex items-center gap-1.5 font-semibold text-slate-300"
      >
        <MessageSquare className="h-3.5 w-3.5 text-sky-400" />
        Officer Comments &amp; Audit Note
      </label>
      <textarea
        id={`officer-comment-${approvalId}`}
        rows={2}
        disabled={!isPending || loading}
        placeholder={
          isPending
            ? "Enter review rationale (recorded in durable approval history)..."
            : "This approval has already been finalized."
        }
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 disabled:opacity-60"
      />

      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          disabled={!isPending || loading}
          onClick={() => void handleAction(onApprove)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <CheckCircle2 className="h-3.5 w-3.5" />
          Approve &amp; Resume
        </button>

        <button
          type="button"
          disabled={!isPending || loading}
          onClick={() => void handleAction(onReject)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3.5 py-2 font-semibold text-rose-200 transition hover:bg-rose-500/25 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <XCircle className="h-3.5 w-3.5" />
          Reject
        </button>

        <button
          type="button"
          disabled={!isPending || loading}
          onClick={() => void handleAction(onCancel)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 font-medium text-slate-300 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Ban className="h-3.5 w-3.5" />
          Cancel Request
        </button>
      </div>
    </div>
  );
}
