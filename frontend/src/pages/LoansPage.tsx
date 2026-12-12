import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  BadgeCheck,
  Calculator,
  FileCheck2,
  FileUp,
  Landmark,
  RefreshCw,
  Send,
  ShieldAlert,
  UserCheck,
} from "lucide-react";
import {
  loanService,
  type LoanApplication,
  type LoanExtractAndValidateResponse,
} from "../api/loanService";
import { ErrorBanner } from "../components/common/ErrorBanner";
import {
  LoanPreValidationPanel,
  type DocumentUploadSlots,
} from "../components/LoanPreValidationPanel";
import { useAuth } from "../context/AuthContext";
import {
  analyzeAadhaarInput,
  extractApiErrorMessage,
  validateLoanClientInputs,
} from "../utils/loanValidation";

const DOC_OPTIONS = ["PAN", "Aadhaar", "Salary Slip", "Bank Statement"];

export function LoansPage() {
  const { user } = useAuth();
  const [applications, setApplications] = useState<LoanApplication[]>([]);
  const [selected, setSelected] = useState<LoanApplication | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [extracting, setExtracting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [ocrResult, setOcrResult] =
    useState<LoanExtractAndValidateResponse | null>(null);

  // Empty initial form fields (auto-filled by OCR or typed by applicant)
  const [applicantName, setApplicantName] = useState("");
  const applicantEmail = "applicant@bank.synthetic.local";
  const applicantPhone = "+91-9000011111";
  const [panNumber, setPanNumber] = useState("");
  const [aadhaarNumber, setAadhaarNumber] = useState("");
  const [employmentType, setEmploymentType] = useState("salaried");
  const [monthlyIncome, setMonthlyIncome] = useState("");
  const [existingEmi, setExistingEmi] = useState("");
  const [bankBranch, setBankBranch] = useState("");
  const [loanType, setLoanType] = useState("personal_loan");
  const [requestedAmount, setRequestedAmount] = useState("");
  const [tenureMonths, setTenureMonths] = useState("");
  const [purpose, setPurpose] = useState("");
  const [selectedDocs, setSelectedDocs] = useState<string[]>([]);
  const [docNotes, setDocNotes] = useState("");
  const [slots, setSlots] = useState<DocumentUploadSlots>({
    panFile: null,
    aadhaarFile: null,
    salaryFile: null,
    bankFile: null,
    combinedFile: null,
  });

  const loadApplications = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await loanService.listApplications();
      setApplications(rows);
      if (rows.length > 0) {
        setSelected((prev) =>
          prev ? rows.find((r) => r.id === prev.id) ?? rows[0] : rows[0]
        );
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load loan applications"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadApplications();
  }, [loadApplications]);

  const toggleDoc = (doc: string) => {
    setSelectedDocs((prev) =>
      prev.includes(doc) ? prev.filter((d) => d !== doc) : [...prev, doc]
    );
  };

  const runOcrExtraction = useCallback(
    async (nextSlots: DocumentUploadSlots) => {
      setExtracting(true);
      setError(null);
      try {
        const fd = new FormData();
        fd.append("applicant_name", applicantName);
        fd.append("pan_number", panNumber);
        fd.append("aadhaar_number", aadhaarNumber);
        fd.append("monthly_income", monthlyIncome);
        fd.append("existing_emi", existingEmi || "0");
        fd.append("requested_amount", requestedAmount);
        fd.append("tenure_months", tenureMonths || "24");
        fd.append("bank_branch", bankBranch);
        fd.append("submitted_documents", selectedDocs.join(","));
        fd.append("document_text", docNotes);
        if (nextSlots.panFile) fd.append("pan_file", nextSlots.panFile);
        if (nextSlots.aadhaarFile) fd.append("aadhaar_file", nextSlots.aadhaarFile);
        if (nextSlots.salaryFile) fd.append("salary_file", nextSlots.salaryFile);
        if (nextSlots.bankFile) fd.append("bank_statement_file", nextSlots.bankFile);
        if (nextSlots.combinedFile) fd.append("file", nextSlots.combinedFile);

        const res = await loanService.extractAndValidate(fd);
        setOcrResult(res);

        // Auto-populate only empty fields so manual entries are preserved for mismatch checking
        const ext = res.extracted_fields;
        if (!applicantName.trim() && ext.applicant_name) {
          setApplicantName(ext.applicant_name);
        }
        if (!panNumber.trim() && ext.pan_number) {
          setPanNumber(ext.pan_number);
        }
        if (!aadhaarNumber.trim() && ext.aadhaar_number) {
          setAadhaarNumber(ext.aadhaar_number);
        }
        if (!monthlyIncome.trim() && ext.monthly_income != null) {
          setMonthlyIncome(String(ext.monthly_income));
        }
        if (!bankBranch.trim() && ext.bank_branch) {
          setBankBranch(ext.bank_branch);
        }
        if (res.detected_documents.length > 0) {
          setSelectedDocs((prev) =>
            Array.from(new Set([...prev, ...res.detected_documents]))
          );
        }
      } catch (err) {
        setError(extractApiErrorMessage(err, "Document OCR extraction failed"));
      } finally {
        setExtracting(false);
      }
    },
    [
      applicantName,
      panNumber,
      aadhaarNumber,
      monthlyIncome,
      existingEmi,
      requestedAmount,
      tenureMonths,
      bankBranch,
      selectedDocs,
      docNotes,
    ]
  );

  const handleFileChange = (slot: keyof DocumentUploadSlots, file: File | null) => {
    const nextSlots = { ...slots, [slot]: file };
    setSlots(nextSlots);
    void runOcrExtraction(nextSlots);
  };

  const aadhaarInfo = analyzeAadhaarInput(aadhaarNumber);
  const clientValidationErrors = validateLoanClientInputs({
    applicantName,
    panNumber,
    aadhaarNumber,
    monthlyIncome,
    requestedAmount,
    tenureMonths,
    docNotes,
  });
  const serverBlockingErrors = [
    ...(ocrResult?.validation.invalid_documents || []),
    ...(ocrResult?.validation.mismatches || []),
  ];
  const hasBlockingErrors =
    clientValidationErrors.length > 0 || serverBlockingErrors.length > 0;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (hasBlockingErrors) {
      setError([...clientValidationErrors, ...serverBlockingErrors].join(" "));
      return;
    }
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const hasFiles = Boolean(
        slots.panFile ||
          slots.aadhaarFile ||
          slots.salaryFile ||
          slots.bankFile ||
          slots.combinedFile
      );
      let res;
      if (hasFiles) {
        const fd = new FormData();
        fd.append("applicant_name", applicantName);
        fd.append("applicant_email", applicantEmail);
        fd.append("applicant_phone", applicantPhone);
        fd.append("pan_number", panNumber);
        fd.append("aadhaar_number", aadhaarNumber);
        fd.append("employment_type", employmentType);
        fd.append("monthly_income", monthlyIncome);
        fd.append("existing_emi", existingEmi || "0");
        fd.append("bank_branch", bankBranch || "Retail Lending Desk");
        fd.append("loan_type", loanType);
        fd.append("requested_amount", requestedAmount);
        fd.append("tenure_months", tenureMonths);
        fd.append("purpose", purpose || "Online banking loan request");
        fd.append("submitted_documents", selectedDocs.join(","));
        fd.append("document_text", docNotes);
        fd.append("officer_id", user?.username || "claims.analyst");
        if (slots.panFile) fd.append("pan_file", slots.panFile);
        if (slots.aadhaarFile) fd.append("aadhaar_file", slots.aadhaarFile);
        if (slots.salaryFile) fd.append("salary_file", slots.salaryFile);
        if (slots.bankFile) fd.append("bank_statement_file", slots.bankFile);
        if (slots.combinedFile) fd.append("file", slots.combinedFile);
        res = await loanService.applyWithPdf(fd);
      } else {
        res = await loanService.applyJson({
          applicant_name: applicantName,
          applicant_email: applicantEmail,
          applicant_phone: applicantPhone,
          pan_number: panNumber,
          aadhaar_number: aadhaarNumber,
          employment_type: employmentType,
          monthly_income: Number(monthlyIncome),
          existing_emi: Number(existingEmi || "0"),
          bank_branch: bankBranch || "Retail Lending Desk",
          loan_type: loanType,
          requested_amount: Number(requestedAmount),
          tenure_months: Number(tenureMonths),
          purpose: purpose || "Online banking loan request",
          submitted_documents: selectedDocs,
          document_text: docNotes,
          officer_id: user?.username || "claims.analyst",
        });
      }
      setFeedback(
        `Submitted ${res.application_number} (${res.task_code}) to LoanGuard 6-Agent LangGraph pipeline.`
      );
      setSlots({
        panFile: null,
        aadhaarFile: null,
        salaryFile: null,
        bankFile: null,
        combinedFile: null,
      });
      setOcrResult(null);
      await loadApplications();
      const detail = await loanService.getApplication(res.application_id);
      setSelected(detail);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Loan submission failed"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <Landmark className="h-5 w-5 text-emerald-400" />
            LoanGuard — Online Loan Verification &amp; Approval
          </h2>
          <p className="text-xs text-slate-400">
            6-Agent LangGraph pipeline: Document Verification, KYC, Financial EMI/DTI
            Assessment, Fraud Screening, Eligibility Policy &amp; Decision Orchestrator
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadApplications()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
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

      {/* Online Loan Application Form */}
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
      >
        <h3 className="text-sm font-semibold text-white">
          New Online Bank Loan Application
        </h3>

        {/* Document Upload & OCR Auto-Fill Section directly inside the application page */}
        <LoanPreValidationPanel
          slots={slots}
          onFileChange={handleFileChange}
          extracting={extracting}
          ocrResult={ocrResult}
          onRevalidate={() => void runOcrExtraction(slots)}
        />

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label htmlFor="loan-name" className="mb-1 block text-slate-300">
              Applicant Full Name
            </label>
            <input
              id="loan-name"
              required
              placeholder="Auto-filled from documents or enter full name"
              value={applicantName}
              onChange={(e) => setApplicantName(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="loan-pan" className="mb-1 block text-slate-300">
              Synthetic PAN Number
            </label>
            <input
              id="loan-pan"
              required
              placeholder="e.g. ABCDE1234F or TEST-PAN-ABCDE1234F"
              value={panNumber}
              onChange={(e) => setPanNumber(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="loan-aadhaar" className="mb-1 block text-slate-300">
              Synthetic Aadhaar Number (Must be 12 digits)
            </label>
            <input
              id="loan-aadhaar"
              required
              placeholder="12 numeric digits (e.g. 543219876542)"
              value={aadhaarNumber}
              onChange={(e) => setAadhaarNumber(e.target.value)}
              className={`w-full rounded-lg border bg-slate-950 px-3 py-2 font-mono text-slate-100 placeholder:text-slate-600 ${
                !aadhaarNumber || aadhaarInfo.isValid
                  ? "border-slate-700"
                  : "border-rose-500"
              }`}
            />
            <p
              className={`mt-1 text-[10px] ${
                aadhaarInfo.isValid
                  ? "text-emerald-400"
                  : aadhaarNumber
                    ? "text-rose-400"
                    : "text-slate-500"
              }`}
            >
              {aadhaarInfo.statusMessage}
            </p>
          </div>

          <div>
            <label htmlFor="loan-income" className="mb-1 block text-slate-300">
              Monthly Income (INR)
            </label>
            <input
              id="loan-income"
              type="number"
              required
              placeholder="e.g. 85000"
              value={monthlyIncome}
              onChange={(e) => setMonthlyIncome(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="loan-existing-emi" className="mb-1 block text-slate-300">
              Existing Monthly EMI (INR)
            </label>
            <input
              id="loan-existing-emi"
              type="number"
              placeholder="0"
              value={existingEmi}
              onChange={(e) => setExistingEmi(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="loan-emp" className="mb-1 block text-slate-300">
              Employment Type
            </label>
            <select
              id="loan-emp"
              value={employmentType}
              onChange={(e) => setEmploymentType(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
            >
              <option value="salaried">Salaried</option>
              <option value="self_employed">Self Employed</option>
              <option value="business">Business Owner</option>
            </select>
          </div>

          <div>
            <label htmlFor="loan-amount" className="mb-1 block text-slate-300">
              Requested Loan Amount (INR)
            </label>
            <input
              id="loan-amount"
              type="number"
              required
              placeholder="e.g. 75000"
              value={requestedAmount}
              onChange={(e) => setRequestedAmount(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="loan-tenure" className="mb-1 block text-slate-300">
              Tenure (Months)
            </label>
            <input
              id="loan-tenure"
              type="number"
              required
              placeholder="e.g. 24"
              value={tenureMonths}
              onChange={(e) => setTenureMonths(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="loan-type" className="mb-1 block text-slate-300">
              Loan Product
            </label>
            <select
              id="loan-type"
              value={loanType}
              onChange={(e) => setLoanType(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
            >
              <option value="personal_loan">Personal Loan</option>
              <option value="home_loan">Home Loan</option>
              <option value="auto_loan">Auto Loan</option>
              <option value="business_credit">MSME Business Credit</option>
            </select>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="loan-branch" className="mb-1 block text-slate-300">
              Bank Branch / Desk
            </label>
            <input
              id="loan-branch"
              placeholder="e.g. HDFC Retail Lending Desk"
              value={bankBranch}
              onChange={(e) => setBankBranch(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="loan-purpose" className="mb-1 block text-slate-300">
              Loan Purpose
            </label>
            <input
              id="loan-purpose"
              placeholder="e.g. Personal loan & disbursement"
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-800 pt-3">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-slate-400">Submitted Documents:</span>
            {DOC_OPTIONS.map((doc) => (
              <label key={doc} className="inline-flex items-center gap-1.5 text-slate-200">
                <input
                  type="checkbox"
                  checked={selectedDocs.includes(doc)}
                  onChange={() => toggleDoc(doc)}
                />
                {doc}
              </label>
            ))}
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-300 hover:border-emerald-500">
            <FileUp className="h-3.5 w-3.5 text-emerald-400" />
            <span>
              {slots.combinedFile
                ? slots.combinedFile.name
                : "Attach Combined Salary/KYC PDF (optional)"}
            </span>
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/*"
              className="hidden"
              onChange={(e) =>
                handleFileChange("combinedFile", e.target.files?.[0] ?? null)
              }
            />
          </label>
        </div>

        <div className="grid gap-3 sm:grid-cols-4">
          <input
            aria-label="Additional Document Notes"
            placeholder="Optional document notes or OCR text..."
            value={docNotes}
            onChange={(e) => setDocNotes(e.target.value)}
            className="sm:col-span-3 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
          />
          <button
            type="submit"
            disabled={submitting || hasBlockingErrors}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            {submitting ? "Processing..." : "Submit Loan Application"}
          </button>
        </div>

        {hasBlockingErrors && (
          <div
            role="alert"
            className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
          >
            {[...clientValidationErrors, ...serverBlockingErrors].join(" ")}
          </div>
        )}
      </form>

      {/* Applications List + 6-Agent Pipeline Breakdown */}
      <div className="grid gap-6 lg:grid-cols-5">
        <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/70 p-4 lg:col-span-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Loan Applications ({applications.length})
          </h3>
          {applications.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">
              No loan applications submitted yet.
            </p>
          ) : (
            <div className="space-y-2">
              {applications.map((app) => (
                <button
                  key={app.id}
                  type="button"
                  onClick={() => setSelected(app)}
                  className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                    selected?.id === app.id
                      ? "border-emerald-500/60 bg-emerald-500/10"
                      : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-semibold text-white">
                      {app.application_number}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-emerald-300">
                      {app.status}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-200">{app.applicant_name}</p>
                  <p className="text-[11px] text-slate-400">
                    INR {app.requested_amount.toLocaleString()} | DTI{" "}
                    {(app.dti_ratio * 100).toFixed(1)}% | {app.loan_type}
                  </p>
                </button>
              ))}
            </div>
          )}
        </section>

        <section
          data-testid="loan-agent-dossier"
          className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 text-xs lg:col-span-3"
        >
          {!selected ? (
            <p className="py-10 text-center text-slate-500">
              Submit or select a loan application to view the 6-agent verification dossier.
            </p>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                <div>
                  <h3 className="text-base font-bold text-white">
                    {selected.application_number} — {selected.applicant_name}
                  </h3>
                  <p className="font-mono text-[11px] text-slate-400">
                    PAN: {selected.masked_pan} | Aadhaar: {selected.masked_aadhaar}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-sm font-bold text-emerald-300">
                    INR {selected.requested_amount.toLocaleString()} ({selected.tenure_months}m)
                  </p>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-amber-300">
                    Status: {selected.status}
                  </span>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <p className="flex items-center gap-1.5 font-semibold text-sky-300">
                    <FileCheck2 className="h-3.5 w-3.5" />
                    A. Document Verification Agent
                  </p>
                  <p className="mt-1 text-slate-300">
                    Detected: {(selected.document_verification_result?.detected_documents || []).join(", ") || "None"}
                  </p>
                  <p className="text-slate-400">
                    Missing: {(selected.document_verification_result?.missing_documents || []).join(", ") || "None"}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <p className="flex items-center gap-1.5 font-semibold text-emerald-300">
                    <UserCheck className="h-3.5 w-3.5" />
                    B. KYC Verification Agent
                  </p>
                  <p className="mt-1 text-slate-300">
                    Verified: {String(Boolean(selected.kyc_result?.verified))} | Watchlist:{" "}
                    {selected.kyc_result?.watchlist_hit ? "MATCH" : "Clear"}
                  </p>
                  <p className="text-slate-400">
                    {(selected.kyc_result?.reasons || [])[0] || "Pending"}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <p className="flex items-center gap-1.5 font-semibold text-indigo-300">
                    <Calculator className="h-3.5 w-3.5" />
                    C. Financial Assessment Agent
                  </p>
                  <p className="mt-1 text-slate-300">
                    Proposed EMI: INR {(selected.financial_result?.proposed_emi ?? selected.proposed_emi).toLocaleString()}
                  </p>
                  <p className="text-slate-400">
                    DTI: {selected.financial_result?.dti_percent ?? (selected.dti_ratio * 100).toFixed(1)}% (
                    {selected.financial_result?.repayment_capacity || "pending"})
                  </p>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <p className="flex items-center gap-1.5 font-semibold text-amber-300">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    E. Fraud Detection Agent
                  </p>
                  <p className="mt-1 text-slate-300">
                    Score: {selected.fraud_result?.fraud_score ?? 0} | Alert:{" "}
                    {selected.fraud_result?.fraud_alert ? "FLAGGED" : "Clean"}
                  </p>
                  <p className="text-slate-400">
                    {(selected.fraud_result?.reasons || [])[0] || "Pending"}
                  </p>
                </div>
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                <p className="flex items-center gap-1.5 font-semibold text-emerald-300">
                  <BadgeCheck className="h-3.5 w-3.5" />
                  D &amp; F. Eligibility &amp; Decision Orchestrator
                </p>
                <p className="mt-1 text-slate-200">
                  Recommendation:{" "}
                  <strong>{selected.eligibility_result?.recommendation || "pending"}</strong>
                  {selected.decision_result?.sanction_reference
                    ? ` | Sanction Ref: ${selected.decision_result.sanction_reference}`
                    : ""}
                </p>
                <ul className="mt-1 list-disc pl-4 text-slate-400">
                  {(selected.eligibility_result?.reasons || []).map((r, idx) => (
                    <li key={idx}>{r}</li>
                  ))}
                </ul>
                {selected.status === "waiting_approval" && (
                  <Link
                    to="/approvals"
                    className="mt-2 inline-block rounded-lg bg-amber-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-amber-400"
                  >
                    Review in Human Approvals Queue →
                  </Link>
                )}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
