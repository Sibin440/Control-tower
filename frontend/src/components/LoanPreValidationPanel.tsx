import {
  AlertTriangle,
  CheckCircle2,
  FileCheck2,
  FileUp,
  Loader2,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import type { LoanExtractAndValidateResponse } from "../api/loanService";

export interface DocumentUploadSlots {
  panFile: File | null;
  aadhaarFile: File | null;
  salaryFile: File | null;
  bankFile: File | null;
  combinedFile?: File | null;
}

interface LoanPreValidationPanelProps {
  slots: DocumentUploadSlots;
  onFileChange: (slot: keyof DocumentUploadSlots, file: File | null) => void;
  extracting: boolean;
  ocrResult: LoanExtractAndValidateResponse | null;
  onRevalidate: () => void;
}

export function LoanPreValidationPanel({
  slots,
  onFileChange,
  extracting,
  ocrResult,
  onRevalidate,
}: LoanPreValidationPanelProps) {
  const uploadItems: Array<{
    key: keyof DocumentUploadSlots;
    label: string;
    docType: string;
    file: File | null | undefined;
  }> = [
    { key: "aadhaarFile", label: "Aadhaar Card", docType: "Aadhaar", file: slots.aadhaarFile },
    { key: "panFile", label: "PAN Card", docType: "PAN", file: slots.panFile },
    { key: "salaryFile", label: "Salary Slip", docType: "Salary Slip", file: slots.salaryFile },
    { key: "bankFile", label: "Bank Statement", docType: "Bank Statement", file: slots.bankFile },
  ];

  const v = ocrResult?.validation;
  const hasAnyUpload = Boolean(
    slots.aadhaarFile || slots.panFile || slots.salaryFile || slots.bankFile || slots.combinedFile
  );

  return (
    <div
      className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs"
      data-testid="loan-document-upload-section"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="flex items-center gap-1.5 font-semibold text-white">
            <Sparkles className="h-3.5 w-3.5 text-emerald-400" />
            Required Documents Upload &amp; AI/OCR Auto-Fill
          </p>
          <p className="text-[11px] text-slate-400">
            Upload Aadhaar, PAN, Salary Slip, and Bank Statement (PDF, PNG, JPG, TXT).
            OCR &amp; AI will automatically extract details, fill empty fields, and validate
            against bank policies before submission.
          </p>
        </div>

        <button
          type="button"
          onClick={onRevalidate}
          disabled={extracting}
          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-50"
        >
          {extracting ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Extracting &amp; Validating...
            </>
          ) : (
            <>
              <FileCheck2 className="h-3.5 w-3.5" />
              Extract &amp; Validate Docs
            </>
          )}
        </button>
      </div>

      {/* 4 Required Document Slots */}
      <div className="grid gap-3 sm:grid-cols-4">
        {uploadItems.map((item) => {
          const docMeta = ocrResult?.per_document.find(
            (d) => d.doc_type === item.docType
          );
          return (
            <label
              key={item.key}
              className={`flex cursor-pointer flex-col justify-between gap-1.5 rounded-lg border border-dashed p-3 transition ${
                item.file
                  ? docMeta && !docMeta.valid
                    ? "border-rose-500/70 bg-rose-950/20"
                    : "border-emerald-500/60 bg-emerald-950/15"
                  : "border-slate-700 bg-slate-900/70 hover:border-emerald-500"
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="flex items-center gap-1.5 font-medium text-slate-200">
                  <FileUp className="h-3.5 w-3.5 text-emerald-400" />
                  {item.label}
                </span>
                {docMeta && (
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                      docMeta.valid
                        ? "bg-emerald-500/20 text-emerald-300"
                        : "bg-rose-500/20 text-rose-300"
                    }`}
                  >
                    {docMeta.valid ? "OCR OK" : "Invalid"}
                  </span>
                )}
              </div>
              <span className="truncate text-[11px] text-slate-400">
                {item.file ? item.file.name : "Upload PDF / Image / TXT"}
              </span>
              {docMeta?.extracted_fields?.applicant_name && (
                <span className="truncate text-[10px] text-sky-300">
                  Name: {docMeta.extracted_fields.applicant_name}
                </span>
              )}
              <input
                type="file"
                aria-label={`Upload ${item.label}`}
                accept=".pdf,.png,.jpg,.jpeg,.webp,.txt,application/pdf,image/*,text/plain"
                className="hidden"
                onChange={(e) => onFileChange(item.key, e.target.files?.[0] ?? null)}
              />
            </label>
          );
        })}
      </div>

      {/* Live Pre-Submission OCR & Policy Validation Report */}
      {ocrResult && (hasAnyUpload || v) && v && (
        <div
          className="space-y-2.5 rounded-lg border border-slate-800 bg-slate-900/80 p-3"
          data-testid="pre-submission-validation"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-semibold text-slate-200">
              Pre-Submission OCR &amp; Bank Policy Validation
            </p>
            <span
              className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase ${
                v.valid_for_submission && v.policy_warnings.length === 0
                  ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                  : "border-amber-500/40 bg-amber-500/15 text-amber-300"
              }`}
            >
              {v.valid_for_submission && v.policy_warnings.length === 0
                ? "Ready for Submission"
                : v.valid_for_submission
                  ? "Submittable (Policy Warnings)"
                  : "Blocked — Fix Issues Before Applying"}
            </span>
          </div>

          {(v.invalid_documents.length > 0 ||
            v.mismatches.length > 0 ||
            v.missing_information.length > 0 ||
            v.policy_warnings.length > 0) && (
            <div className="grid gap-2 sm:grid-cols-2">
              {v.invalid_documents.length > 0 && (
                <div className="rounded border border-rose-500/40 bg-rose-950/20 p-2.5 text-rose-200">
                  <p className="flex items-center gap-1 font-semibold text-rose-300">
                    <XCircle className="h-3.5 w-3.5" />
                    Invalid Documents / IDs
                  </p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px]">
                    {v.invalid_documents.map((msg, i) => (
                      <li key={i}>{msg}</li>
                    ))}
                  </ul>
                </div>
              )}

              {v.mismatches.length > 0 && (
                <div className="rounded border border-rose-500/40 bg-rose-950/20 p-2.5 text-rose-200">
                  <p className="flex items-center gap-1 font-semibold text-rose-300">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    Mismatched Data
                  </p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px]">
                    {v.mismatches.map((msg, i) => (
                      <li key={i}>{msg}</li>
                    ))}
                  </ul>
                </div>
              )}

              {v.missing_information.length > 0 && (
                <div className="rounded border border-amber-500/40 bg-amber-950/20 p-2.5 text-amber-200">
                  <p className="flex items-center gap-1 font-semibold text-amber-300">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Missing Information
                  </p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px]">
                    {v.missing_information.map((msg, i) => (
                      <li key={i}>{msg}</li>
                    ))}
                  </ul>
                </div>
              )}

              {v.policy_warnings.length > 0 && (
                <div className="rounded border border-orange-500/40 bg-orange-950/20 p-2.5 text-orange-200">
                  <p className="flex items-center gap-1 font-semibold text-orange-300">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Bank Policy Alerts
                  </p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11px]">
                    {v.policy_warnings.map((msg, i) => (
                      <li key={i}>{msg}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {v.policy_checks.length > 0 && (
            <div className="grid gap-1.5 sm:grid-cols-5">
              {v.policy_checks.map((chk) => (
                <div
                  key={chk.rule}
                  className="flex items-start justify-between gap-1.5 rounded border border-slate-800 bg-slate-950/70 px-2.5 py-1.5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[10px] font-semibold text-slate-300">
                      {chk.rule}
                    </p>
                    <p className="truncate text-[10px] text-slate-400">
                      {chk.actual_value}
                    </p>
                  </div>
                  {chk.passed ? (
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                  ) : (
                    <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
