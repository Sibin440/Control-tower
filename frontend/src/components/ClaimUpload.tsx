import { useState } from "react";
import { FileUp, Send } from "lucide-react";
import type { ClaimRecord } from "../types/claims";

interface ClaimUploadProps {
  claims: ClaimRecord[];
  submitting: boolean;
  onSubmitSynthetic: (claimId: number, officerId: string, notes: string) => Promise<void>;
  onSubmitPdf: (file: File, officerId: string, amount?: string) => Promise<void>;
}

export function ClaimUpload({
  claims,
  submitting,
  onSubmitSynthetic,
  onSubmitPdf,
}: ClaimUploadProps) {
  const [mode, setMode] = useState<"synthetic" | "pdf">("synthetic");
  const [selectedClaimId, setSelectedClaimId] = useState<string>("");
  const [officerId, setOfficerId] = useState<string>("claims.analyst");
  const [notes, setNotes] = useState<string>("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [pdfAmount, setPdfAmount] = useState<string>("18500");

  const effectiveClaimId =
    selectedClaimId || (claims.length > 0 ? String(claims[0].id) : "");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (mode === "synthetic") {
      if (!effectiveClaimId) return;
      await onSubmitSynthetic(Number(effectiveClaimId), officerId, notes);
      setNotes("");
    } else if (pdfFile) {
      await onSubmitPdf(pdfFile, officerId, pdfAmount);
      setPdfFile(null);
    }
  };

  return (
    <section
      aria-label="Submit Claim"
      className="rounded-xl border border-slate-800 bg-slate-900/80 p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <h2 className="text-base font-semibold text-white">
            Submit Claim to LangGraph Workflow
          </h2>
          <p className="text-xs text-slate-400">
            Select a synthetic banking/loan approval request or upload a PDF (Bank,
            Loan Ref, Amount, KYC details) for automated extraction, Security Shield
            scan, KYC/Fraud checks, and Checkpoint governance.
          </p>
        </div>

        <div className="flex rounded-lg border border-slate-700 bg-slate-950 p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setMode("synthetic")}
            className={`rounded-md px-3 py-1 font-medium ${
              mode === "synthetic"
                ? "bg-emerald-500/20 text-emerald-300"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Synthetic Claim
          </button>
          <button
            type="button"
            onClick={() => setMode("pdf")}
            className={`rounded-md px-3 py-1 font-medium ${
              mode === "pdf"
                ? "bg-emerald-500/20 text-emerald-300"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Upload PDF
          </button>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 grid gap-4 sm:grid-cols-2">
        {mode === "synthetic" ? (
          <div className="sm:col-span-2">
            <label
              htmlFor="synthetic-claim-select"
              className="mb-1.5 block text-xs font-medium text-slate-300"
            >
              Select Banking / Loan Request
            </label>
            <select
              id="synthetic-claim-select"
              value={effectiveClaimId}
              onChange={(e) => setSelectedClaimId(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            >
              {claims.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.claim_number} — {c.provider_name} (INR{" "}
                  {c.claimed_amount.toLocaleString()}) [{c.status}]
                  {c.fraud_flag ? " ⚠ Fraud Flag" : ""}
                </option>
              ))}
            </select>
          </div>
        ) : (
          <>
            <div>
              <label
                htmlFor="claim-pdf-input"
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Upload Synthetic Claim PDF
              </label>
              <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-300 hover:border-emerald-500">
                <FileUp className="h-4 w-4 text-emerald-400" />
                <span>{pdfFile ? pdfFile.name : "Choose PDF file..."}</span>
                <input
                  id="claim-pdf-input"
                  type="file"
                  accept=".pdf,application/pdf"
                  className="hidden"
                  onChange={(e) => setPdfFile(e.target.files?.[0] ?? null)}
                />
              </label>
            </div>
            <div>
              <label
                htmlFor="pdf-amount-input"
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Fallback Claimed Amount (INR)
              </label>
              <input
                id="pdf-amount-input"
                type="number"
                value={pdfAmount}
                onChange={(e) => setPdfAmount(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
          </>
        )}

        <div>
          <label
            htmlFor="officer-id-input"
            className="mb-1.5 block text-xs font-medium text-slate-300"
          >
            Submitting Officer ID
          </label>
          <input
            id="officer-id-input"
            type="text"
            value={officerId}
            onChange={(e) => setOfficerId(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
        </div>

        {mode === "synthetic" && (
          <div>
            <label
              htmlFor="claim-notes-input"
              className="mb-1.5 block text-xs font-medium text-slate-300"
            >
              Banking / Loan &amp; KYC Input Text
            </label>
            <input
              id="claim-notes-input"
              type="text"
              placeholder="e.g. Bank: HDFC Retail | Loan Ref: LN-2026-09 | Amount: 45000 | Purpose: Personal Loan KYC"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            />
          </div>
        )}

        <div className="flex justify-end sm:col-span-2">
          <button
            type="submit"
            disabled={
              submitting ||
              (mode === "synthetic" ? !effectiveClaimId : !pdfFile)
            }
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            {submitting ? "Submitting..." : "Submit Claim Workflow"}
          </button>
        </div>
      </form>
    </section>
  );
}
