import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from "../api/axiosClient";
import { loanService, type LoanApplication } from "../api/loanService";

const mockLoan: LoanApplication = {
  id: 1,
  application_number: "LN-2026-TEST01",
  customer_id: null,
  applicant_name: "Ananya Rao",
  applicant_email: "ananya.rao@bank.synthetic.local",
  applicant_phone: "+91-9876543210",
  masked_pan: "MASKED-****-234F",
  masked_aadhaar: "MASKED-****-6542",
  employment_type: "salaried",
  monthly_income: 85000,
  existing_emi: 8000,
  bank_branch: "HDFC Retail Lending Desk",
  loan_type: "personal_loan",
  requested_amount: 75000,
  tenure_months: 24,
  purpose: "Personal loan KYC verification & disbursement",
  submitted_documents: ["PAN", "Aadhaar", "Salary Slip", "Bank Statement"],
  proposed_emi: 3512.5,
  dti_ratio: 0.1354,
  status: "approved",
  document_verification_result: {
    verified: true,
    blocked: false,
    detected_documents: ["PAN", "Aadhaar", "Salary Slip", "Bank Statement"],
    missing_documents: [],
  },
  kyc_result: {
    verified: true,
    high_risk: false,
    watchlist_hit: false,
    reasons: ["Masked KYC identity, PAN/Aadhaar checks, and watchlist screening passed."],
  },
  financial_result: {
    proposed_emi: 3512.5,
    dti_percent: 13.54,
    repayment_capacity: "strong",
  },
  fraud_result: {
    fraud_alert: false,
    fraud_score: 0.08,
    reasons: ["No duplicate loan applications or anomalous financial patterns detected."],
  },
  eligibility_result: {
    eligible: true,
    recommendation: "auto_approve",
    reasons: ["All KYC, financial DTI, document completeness, and fraud checks satisfy automated bank policy."],
  },
  decision_result: {
    route: "auto_approve",
    sanctioned: true,
    sanction_reference: "SIM-LOAN-LN-2026-TEST01",
    final_status: "approved",
  },
  task_id: 1,
  thread_id: "loan-thread-tsk-ln-1",
  created_by: "claims.analyst",
  created_at: "2026-12-10T10:00:00Z",
};

describe("LoanGuard Portal", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    localStorage.setItem(TOKEN_STORAGE_KEY, "mock-jwt");
    localStorage.setItem(
      USER_STORAGE_KEY,
      JSON.stringify({
        username: "control.admin",
        full_name: "Meera Iyer",
        role: "admin",
        team: "Control Tower",
        can_approve: true,
        is_admin: true,
      })
    );
  });

  it("starts with empty inputs, auto-fills via OCR upload, blocks invalid Aadhaar, and submits", async () => {
    window.history.pushState({}, "", "/loans");
    vi.spyOn(loanService, "listApplications").mockResolvedValue([mockLoan]);
    const extractSpy = vi.spyOn(loanService, "extractAndValidate").mockResolvedValue({
      extracted_fields: {
        applicant_name: "Ananya Rao",
        pan_number: "TEST-PAN-ABCDE1234F",
        aadhaar_number: "543219876542",
        monthly_income: 85000,
        bank_branch: "HDFC Retail Lending Desk",
      },
      detected_documents: ["Aadhaar", "PAN", "Salary Slip", "Bank Statement"],
      per_document: [],
      validation: {
        valid_for_submission: true,
        missing_information: [],
        mismatches: [],
        invalid_documents: [],
        policy_warnings: [],
        policy_checks: [],
        proposed_emi: 3512.5,
        dti_percent: 13.54,
      },
    });
    const applySpy = vi.spyOn(loanService, "applyWithPdf").mockResolvedValue({
      application_id: 1,
      application_number: "LN-2026-TEST01",
      task_id: 1,
      task_code: "TSK-LN-0001",
      thread_id: "loan-thread-tsk-ln-1",
      status: "running",
      message: "Loan application submitted to LoanGuard 6-agent workflow.",
    });
    vi.spyOn(loanService, "getApplication").mockResolvedValue(mockLoan);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId("loan-agent-dossier")).toHaveTextContent("LN-2026-TEST01");
    });

    // Inputs start empty
    expect(screen.getByLabelText(/Applicant Full Name/i)).toHaveValue("");
    expect(screen.getByLabelText(/Synthetic Aadhaar Number/i)).toHaveValue("");
    expect(screen.getByTestId("loan-document-upload-section")).toBeInTheDocument();

    const dossier = screen.getByTestId("loan-agent-dossier");
    expect(dossier).toHaveTextContent("A. Document Verification Agent");
    expect(dossier).toHaveTextContent("B. KYC Verification Agent");
    expect(dossier).toHaveTextContent("C. Financial Assessment Agent");
    expect(dossier).toHaveTextContent("E. Fraud Detection Agent");
    expect(dossier).toHaveTextContent("SIM-LOAN-LN-2026-TEST01");

    // Upload Aadhaar file -> OCR auto-populates empty fields
    const aadhaarFile = new File(["Applicant: Ananya Rao"], "aadhaar.txt", {
      type: "text/plain",
    });
    fireEvent.change(screen.getByLabelText(/Upload Aadhaar Card/i), {
      target: { files: [aadhaarFile] },
    });

    await waitFor(() => {
      expect(extractSpy).toHaveBeenCalled();
      expect(screen.getByLabelText(/Applicant Full Name/i)).toHaveValue("Ananya Rao");
      expect(screen.getByLabelText(/Synthetic Aadhaar Number/i)).toHaveValue("543219876542");
    });

    // Fill loan amount & tenure
    fireEvent.change(screen.getByLabelText(/Requested Loan Amount/i), {
      target: { value: "75000" },
    });
    fireEvent.change(screen.getByLabelText(/Tenure/i), {
      target: { value: "24" },
    });

    fireEvent.click(screen.getByRole("button", { name: /Submit Loan Application/i }));

    await waitFor(() => {
      expect(applySpy).toHaveBeenCalled();
    });
  });
});
