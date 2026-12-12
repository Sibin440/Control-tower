import { useCallback, useState } from "react";
import { Landmark, Radio, RefreshCw, Send, Sparkles } from "lucide-react";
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
import { VerificationReportCard } from "../components/VerificationReportCard";
import { useAuth } from "../context/AuthContext";
import { useLoanStream } from "../hooks/useLoanStream";
import {
  analyzeAadhaarInput,
  extractApiErrorMessage,
  validateLoanClientInputs,
} from "../utils/loanValidation";

const DOC_TYPES = ["PAN", "Aadhaar", "Salary Slip", "Bank Statement"] as const;

export function ApplicantDashboardPage() {
  const { user } = useAuth();
  const isApplicantOnly = user?.role === "applicant";
  const { applications, connected, loading, error, refresh } = useLoanStream({
    applicantUsername: isApplicantOnly ? user?.username : undefined,
    workflowMode: "two_tier",
  });

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [ocrResult, setOcrResult] =
    useState<LoanExtractAndValidateResponse | null>(null);

  // Empty initial form fields (no hardcoded defaults)
  const [applicantName, setApplicantName] = useState("");
  const [applicantEmail, setApplicantEmail] = useState("");
  const [applicantPhone, setApplicantPhone] = useState("");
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
  const [declaredDocs, setDeclaredDocs] = useState<string[]>([]);
  const [docNotes, setDocNotes] = useState("");

  const [slots, setSlots] = useState<DocumentUploadSlots>({
    panFile: null,
    aadhaarFile: null,
    salaryFile: null,
    bankFile: null,
  });

  const selected: LoanApplication | null =
    applications.find((a) => a.id === selectedId) ?? applications[0] ?? null;

  const toggleDoc = (doc: string) => {
    setDeclaredDocs((prev) =>
      prev.includes(doc) ? prev.filter((d) => d !== doc) : [...prev, doc]
    );
  };

  const runOcrExtraction = useCallback(
    async (nextSlots: DocumentUploadSlots) => {
      setExtracting(true);
      setSubmitError(null);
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
        fd.append("submitted_documents", declaredDocs.join(","));
        fd.append("document_text", docNotes);
        if (nextSlots.panFile) fd.append("pan_file", nextSlots.panFile);
        if (nextSlots.aadhaarFile) fd.append("aadhaar_file", nextSlots.aadhaarFile);
        if (nextSlots.salaryFile) fd.append("salary_file", nextSlots.salaryFile);
        if (nextSlots.bankFile) fd.append("bank_statement_file", nextSlots.bankFile);

        const res = await loanService.extractAndValidate(fd);
        setOcrResult(res);

        const ext = res.extracted_fields;
        if (!applicantName.trim() && ext.applicant_name) setApplicantName(ext.applicant_name);
        if (!panNumber.trim() && ext.pan_number) setPanNumber(ext.pan_number);
        if (!aadhaarNumber.trim() && ext.aadhaar_number) setAadhaarNumber(ext.aadhaar_number);
        if (!monthlyIncome.trim() && ext.monthly_income != null) {
          setMonthlyIncome(String(ext.monthly_income));
        }
        if (!bankBranch.trim() && ext.bank_branch) setBankBranch(ext.bank_branch);
        if (res.detected_documents.length > 0) {
          setDeclaredDocs((prev) =>
            Array.from(new Set([...prev, ...res.detected_documents]))
          );
        }
      } catch (err) {
        setSubmitError(extractApiErrorMessage(err, "Document OCR extraction failed"));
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
      declaredDocs,
      docNotes,
    ]
  );

  const handleFileChange = (slot: keyof DocumentUploadSlots, file: File | null) => {
    const nextSlots = { ...slots, [slot]: file };
    setSlots(nextSlots);
    void runOcrExtraction(nextSlots);
  };

  const loadCleanPreset = () => {
    setApplicantName("Ananya Rao");
    setApplicantEmail("ananya.rao@bank.synthetic.local");
    setApplicantPhone("+91-9876543210");
    setPanNumber("TEST-PAN-ABCDE1234F");
    setAadhaarNumber("TEST-AADHAAR-543219876542");
    setMonthlyIncome("85000");
    setExistingEmi("8000");
    setRequestedAmount("75000");
    setTenureMonths("24");
    setBankBranch("HDFC Retail Lending Desk");
    setPurpose("Home renovation & personal financial support");
    setDeclaredDocs([...DOC_TYPES]);
    setDocNotes(
      "Applicant: Ananya Rao | PAN: TEST-PAN-ABCDE1234F | Aadhaar: TEST-AADHAAR-543219876542 | Monthly Salary: INR 85000"
    );
  };

  const loadMismatchPreset = () => {
    setApplicantName("Rohan Verma");
    setApplicantEmail("rohan.verma@bank.synthetic.local");
    setApplicantPhone("+91-9876500001");
    setPanNumber("TEST-PAN-ROHAN5678K");
    setAadhaarNumber("TEST-AADHAAR-543219876542");
    setMonthlyIncome("90000");
    setExistingEmi("35000");
    setRequestedAmount("250000");
    setTenureMonths("24");
    setBankBranch("HDFC Retail Lending Desk");
    setPurpose("Personal loan request");
    setDeclaredDocs(["PAN", "Aadhaar", "Salary Slip"]); // Missing Bank Statement
    setDocNotes(
      "Applicant: Rohan Verma | PAN: TEST-PAN-ROHAN5678K | Monthly Salary: INR 30000"
    );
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
      setSubmitError([...clientValidationErrors, ...serverBlockingErrors].join(" "));
      return;
    }
    setSubmitting(true);
    setSubmitError(null);
    setFeedback(null);
    try {
      const fd = new FormData();
      fd.append("applicant_name", applicantName);
      fd.append("applicant_email", applicantEmail || "applicant@bank.synthetic.local");
      fd.append("applicant_phone", applicantPhone || "+91-9000011111");
      fd.append("pan_number", panNumber);
      fd.append("aadhaar_number", aadhaarNumber);
      fd.append("employment_type", employmentType);
      fd.append("monthly_income", monthlyIncome);
      fd.append("existing_emi", existingEmi || "0");
      fd.append("bank_branch", bankBranch || "Retail Lending Desk");
      fd.append("loan_type", loanType);
      fd.append("requested_amount", requestedAmount);
      fd.append("tenure_months", tenureMonths);
      fd.append("purpose", purpose || "Online loan application");
      fd.append("submitted_documents", declaredDocs.join(","));
      fd.append("document_text", docNotes);
      fd.append("workflow_mode", "two_tier");
      fd.append("applicant_username", user?.username || "loan.applicant");
      fd.append("officer_id", user?.username || "loan.applicant");
      if (slots.panFile) fd.append("pan_file", slots.panFile);
      if (slots.aadhaarFile) fd.append("aadhaar_file", slots.aadhaarFile);
      if (slots.salaryFile) fd.append("salary_file", slots.salaryFile);
      if (slots.bankFile) fd.append("bank_statement_file", slots.bankFile);

      const res = await loanService.applyWithPdf(fd);
      setFeedback(
        `Application ${res.application_number} submitted for AI & OCR verification.`
      );
      setSelectedId(res.application_id);
      setSlots({ panFile: null, aadhaarFile: null, salaryFile: null, bankFile: null });
      setOcrResult(null);
      await refresh();
    } catch (err) {
      setSubmitError(
        extractApiErrorMessage(err, "Failed to submit loan application")
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6" data-testid="applicant-dashboard">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <Landmark className="h-5 w-5 text-emerald-400" />
            Applicant Loan Portal
          </h2>
          <p className="text-xs text-slate-400">
            Upload Aadhaar, PAN, Salary Slip, and Bank Statement to auto-fill and
            validate your application against bank policies in real time.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
              connected
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-slate-700 bg-slate-800 text-slate-400"
            }`}
          >
            <Radio className="h-3 w-3" />
            {connected ? "Live Status Connected" : "Sync Ready"}
          </span>
          <button
            type="button"
            onClick={() => void refresh()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {(error || submitError) && <ErrorBanner message={submitError || error || ""} />}
      {feedback && (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200"
        >
          {feedback}
        </div>
      )}

      {/* Application Submission Form */}
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">
            Submit New Loan Application &amp; Documents
          </h3>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={loadCleanPreset}
              className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-[11px] text-emerald-300 hover:bg-emerald-500/20"
            >
              <Sparkles className="h-3 w-3" />
              Fill Sample: Clean Eligible
            </button>
            <button
              type="button"
              onClick={loadMismatchPreset}
              className="inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-[11px] text-amber-300 hover:bg-amber-500/20"
            >
              <Sparkles className="h-3 w-3" />
              Fill Sample: Escalation Case
            </button>
          </div>
        </div>

        <LoanPreValidationPanel
          slots={slots}
          onFileChange={handleFileChange}
          extracting={extracting}
          ocrResult={ocrResult}
          onRevalidate={() => void runOcrExtraction(slots)}
        />

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label htmlFor="app-name" className="mb-1 block text-slate-300">
              Applicant Full Name
            </label>
            <input
              id="app-name"
              required
              placeholder="Auto-filled from documents or enter full name"
              value={applicantName}
              onChange={(e) => setApplicantName(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="app-email" className="mb-1 block text-slate-300">
              Email Address
            </label>
            <input
              id="app-email"
              type="email"
              placeholder="e.g. ananya@bank.local"
              value={applicantEmail}
              onChange={(e) => setApplicantEmail(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="app-phone" className="mb-1 block text-slate-300">
              Phone Number
            </label>
            <input
              id="app-phone"
              placeholder="e.g. +91-9876543210"
              value={applicantPhone}
              onChange={(e) => setApplicantPhone(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>

          <div>
            <label htmlFor="app-pan" className="mb-1 block text-slate-300">
              PAN Number
            </label>
            <input
              id="app-pan"
              required
              placeholder="e.g. ABCDE1234F"
              value={panNumber}
              onChange={(e) => setPanNumber(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="app-aadhaar" className="mb-1 block text-slate-300">
              Aadhaar Number (Must be 12 digits)
            </label>
            <input
              id="app-aadhaar"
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
            <label htmlFor="app-emp" className="mb-1 block text-slate-300">
              Employment Type
            </label>
            <select
              id="app-emp"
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
            <label htmlFor="app-income" className="mb-1 block text-slate-300">
              Monthly Income (INR)
            </label>
            <input
              id="app-income"
              type="number"
              required
              placeholder="e.g. 85000"
              value={monthlyIncome}
              onChange={(e) => setMonthlyIncome(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="app-emi" className="mb-1 block text-slate-300">
              Existing Monthly EMI (INR)
            </label>
            <input
              id="app-emi"
              type="number"
              placeholder="0"
              value={existingEmi}
              onChange={(e) => setExistingEmi(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="app-amount" className="mb-1 block text-slate-300">
              Requested Loan Amount (INR)
            </label>
            <input
              id="app-amount"
              type="number"
              required
              placeholder="e.g. 75000"
              value={requestedAmount}
              onChange={(e) => setRequestedAmount(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>

          <div>
            <label htmlFor="app-tenure" className="mb-1 block text-slate-300">
              Tenure (Months)
            </label>
            <input
              id="app-tenure"
              type="number"
              required
              placeholder="e.g. 24"
              value={tenureMonths}
              onChange={(e) => setTenureMonths(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
          <div>
            <label htmlFor="app-type" className="mb-1 block text-slate-300">
              Loan Product
            </label>
            <select
              id="app-type"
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
          <div>
            <label htmlFor="app-branch" className="mb-1 block text-slate-300">
              Bank Branch
            </label>
            <input
              id="app-branch"
              placeholder="e.g. HDFC Retail Lending Desk"
              value={bankBranch}
              onChange={(e) => setBankBranch(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 placeholder:text-slate-600"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-3">
          <div className="flex flex-wrap gap-3">
            <span className="text-slate-400">Submitted Documents:</span>
            {DOC_TYPES.map((doc) => (
              <label key={doc} className="inline-flex items-center gap-1.5 text-slate-300">
                <input
                  type="checkbox"
                  checked={declaredDocs.includes(doc)}
                  onChange={() => toggleDoc(doc)}
                />
                {doc}
              </label>
            ))}
          </div>
          <input
            id="app-purpose"
            aria-label="Loan Purpose"
            placeholder="Loan purpose (optional)..."
            value={purpose}
            onChange={(e) => setPurpose(e.target.value)}
            className="min-w-60 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-slate-100 placeholder:text-slate-600"
          />
        </div>

        <div className="grid gap-3 sm:grid-cols-4">
          <input
            aria-label="Document OCR Notes"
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
            {submitting ? "Verifying..." : "Submit Application"}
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

      {/* Applications Status List + Live Verification Report */}
      <div className="grid gap-6 lg:grid-cols-5">
        <section className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/70 p-4 lg:col-span-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            My Loan Applications ({applications.length})
          </h3>
          {applications.length === 0 ? (
            <p className="py-8 text-center text-xs text-slate-500">
              No applications submitted yet. Upload your documents or fill the form above to apply.
            </p>
          ) : (
            <div className="space-y-2">
              {applications.map((app) => (
                <button
                  key={app.id}
                  type="button"
                  onClick={() => setSelectedId(app.id)}
                  className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                    selected?.id === app.id
                      ? "border-emerald-500/60 bg-emerald-500/10"
                      : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-white">
                      {app.application_number}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-emerald-300">
                      {app.status.replace(/_/g, " ")}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-200">{app.applicant_name}</p>
                  <p className="text-[11px] text-slate-400">
                    INR {app.requested_amount.toLocaleString()} |{" "}
                    {app.loan_type.replace(/_/g, " ")}
                  </p>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-3">
          {!selected ? (
            <p className="py-10 text-center text-xs text-slate-500">
              Select an application to track its live status and AI/OCR verification report.
            </p>
          ) : (
            <VerificationReportCard app={selected} />
          )}
        </section>
      </div>
    </div>
  );
}
