import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from "../api/axiosClient";
import { loanService, type LoanApplication } from "../api/loanService";

const baseReport = {
  overall_status: "issues_detected",
  all_requirements_met: false,
  recommended_agent_action: "reject_and_escalate",
  ocr_engines: ["pypdf_deterministic_ocr"],
  documents: [
    {
      doc_type: "PAN",
      filename: "pan.pdf",
      uploaded: true,
      ocr_engine: "pypdf_deterministic_ocr",
      confidence: 0.92,
      match_status: "mismatch",
      extracted_fields: { applicant_name: "Wrong Name", masked_pan: "MASKED-****-999Z" },
      findings: ["PAN name mismatch"],
    },
  ],
  mismatches: ["PAN name mismatch: document shows 'Wrong Name' vs application 'Rohan Verma'."],
  missing_information: ["Missing required document: Bank Statement."],
  policy_violations: ["Requested loan INR 250,000 exceeds standard policy ceiling INR 100,000."],
  eligibility_checks: [
    {
      rule: "Required Documents Complete",
      policy_limit: "PAN, Aadhaar, Salary Slip, Bank Statement",
      actual_value: "Missing: Bank Statement",
      passed: false,
      category: "documents",
    },
  ],
  summary: "Detected 3 verification issue(s). Forward to Bank Manager.",
};

const pendingIssueLoan: LoanApplication = {
  id: 10,
  application_number: "LN-2026-ESC01",
  customer_id: null,
  applicant_name: "Rohan Verma",
  applicant_email: "rohan@bank.synthetic.local",
  applicant_phone: "+91-9000011111",
  masked_pan: "MASKED-****-678K",
  masked_aadhaar: "MASKED-****-6661",
  employment_type: "salaried",
  monthly_income: 90000,
  existing_emi: 10000,
  bank_branch: "HDFC Retail Lending Desk",
  loan_type: "personal_loan",
  requested_amount: 250000,
  tenure_months: 24,
  purpose: "Personal loan",
  submitted_documents: ["PAN", "Aadhaar", "Salary Slip"],
  workflow_mode: "two_tier",
  applicant_username: "loan.applicant",
  proposed_emi: 11708,
  dti_ratio: 0.24,
  status: "pending_agent_review",
  verification_report: baseReport,
  task_id: 10,
  thread_id: "loan-thread-10",
  created_by: "loan.applicant",
  created_at: "2026-12-11T09:00:00Z",
};

describe("Role-Based Loan Automation Dashboards", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    localStorage.setItem(TOKEN_STORAGE_KEY, "mock-jwt");
  });

  it("renders Applicant Dashboard and submits two-tier loan application", async () => {
    localStorage.setItem(
      USER_STORAGE_KEY,
      JSON.stringify({
        username: "loan.applicant",
        full_name: "Ananya Rao",
        role: "applicant",
        team: "Loan Applicants",
        can_approve: false,
        is_admin: false,
      })
    );
    window.history.pushState({}, "", "/applicant");
    vi.spyOn(loanService, "listApplications").mockResolvedValue([pendingIssueLoan]);
    const applySpy = vi.spyOn(loanService, "applyWithPdf").mockResolvedValue({
      application_id: 10,
      application_number: "LN-2026-ESC01",
      task_id: 10,
      task_code: "TSK-LN-10",
      thread_id: "loan-thread-10",
      status: "running",
      message: "Submitted",
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId("applicant-dashboard")).toBeInTheDocument();
      expect(screen.getByTestId("verification-report-card")).toHaveTextContent("LN-2026-ESC01");
    });

    // Starts empty, then populate via sample preset before submitting
    expect(screen.getByLabelText(/Applicant Full Name/i)).toHaveValue("");
    fireEvent.click(screen.getByRole("button", { name: /Fill Sample: Clean Eligible/i }));

    fireEvent.click(screen.getByRole("button", { name: /Submit Application/i }));
    await waitFor(() => {
      expect(applySpy).toHaveBeenCalled();
    });

    // Entering an Aadhaar with letters (e.g. mom909009090) disables submission & shows numeric digit error
    fireEvent.change(screen.getByLabelText(/Aadhaar Number/i), {
      target: { value: "mom909009090" },
    });
    expect(screen.getByRole("button", { name: /Submit Application/i })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent(/12 numeric digits/i);
  });

  it("renders Agent Verification Desk, blocks approval on mismatch, and forwards to Bank Manager", async () => {
    localStorage.setItem(
      USER_STORAGE_KEY,
      JSON.stringify({
        username: "loan.agent",
        full_name: "Vikram Desai",
        role: "loan_agent",
        team: "Loan Processing Desk",
        can_approve: true,
        is_admin: false,
      })
    );
    window.history.pushState({}, "", "/agent-desk");
    vi.spyOn(loanService, "listApplications").mockResolvedValue([pendingIssueLoan]);
    const agentSpy = vi
      .spyOn(loanService, "submitAgentDecision")
      .mockResolvedValue({ ...pendingIssueLoan, status: "escalated_to_manager" });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId("agent-dashboard")).toBeInTheDocument();
    });

    const approveBtn = screen.getByRole("button", { name: /Approve Application/i });
    expect(approveBtn).toBeDisabled();

    const escalateBtn = screen.getByRole("button", {
      name: /Reject & Forward to Bank Manager/i,
    });
    fireEvent.click(escalateBtn);

    await waitFor(() => {
      expect(agentSpy).toHaveBeenCalledWith(10, "reject_and_escalate", "");
    });
  });

  it("renders Bank Manager Audit Desk and executes final approval/rejection", async () => {
    localStorage.setItem(
      USER_STORAGE_KEY,
      JSON.stringify({
        username: "bank.manager",
        full_name: "Nandini Kulkarni",
        role: "bank_manager",
        team: "Credit Audit & Management",
        can_approve: true,
        is_admin: false,
      })
    );
    window.history.pushState({}, "", "/manager-audit");
    vi.spyOn(loanService, "listApplications").mockResolvedValue([
      {
        ...pendingIssueLoan,
        status: "escalated_to_manager",
        agent_decision: "rejected_forwarded",
        agent_reviewer: "loan.agent",
        agent_notes: "Forwarded due to PAN mismatch",
      },
    ]);
    const mgrSpy = vi
      .spyOn(loanService, "submitManagerDecision")
      .mockResolvedValue({ ...pendingIssueLoan, status: "rejected", manager_decision: "rejected" });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByTestId("manager-dashboard")).toBeInTheDocument();
      expect(screen.getByTestId("verification-report-card")).toHaveTextContent(
        "Forwarded due to PAN mismatch"
      );
    });

    fireEvent.click(screen.getByRole("button", { name: /Final Reject Application/i }));
    await waitFor(() => {
      expect(mgrSpy).toHaveBeenCalledWith(10, "rejected", "");
    });
  });

  it("displays responsible agent ID, rejection reason, failed conditions, remarks, and decision history on Applicant Dashboard", async () => {
    localStorage.setItem(
      USER_STORAGE_KEY,
      JSON.stringify({
        username: "loan.applicant",
        full_name: "Rohan Verma",
        role: "applicant",
        team: "Loan Applicants",
        can_approve: false,
        is_admin: false,
      })
    );
    window.history.pushState({}, "", "/applicant");
    vi.spyOn(loanService, "listApplications").mockResolvedValue([
      {
        ...pendingIssueLoan,
        status: "rejected",
        manager_decision: "rejected",
        manager_reviewer: "bank.manager",
        manager_notes: "Rejected due to income below threshold and missing Bank Statement.",
        decision_history: [
          {
            step: 1,
            timestamp: "2026-12-11T09:00:01Z",
            agent_id: "AGT-004",
            agent_name: "Document Verification Agent",
            stage: "verify_documents",
            outcome: "FLAGGED",
            reason: "Missing required document: Bank Statement.",
            failed_conditions: ["Missing required document: Bank Statement."],
            remarks: "Document completeness check failed.",
          },
          {
            step: 2,
            timestamp: "2026-12-11T09:00:05Z",
            agent_id: "AGT-006",
            agent_name: "Loan Eligibility Agent",
            stage: "evaluate_eligibility",
            outcome: "REJECTED",
            reason: "Monthly income below policy minimum.",
            failed_conditions: ["Minimum Monthly Income >= INR 15,000"],
            remarks: "Policy eligibility failed.",
          },
        ],
        rejection_attribution: {
          is_rejected_or_flagged: true,
          severity: "rejected",
          responsible_agent_id: "AGT-006",
          responsible_agent_name: "Loan Eligibility Agent",
          stage: "evaluate_eligibility",
          rejection_reason: "Monthly income below policy minimum.",
          failed_validation_conditions: [
            "Missing required document: Bank Statement.",
            "Minimum Monthly Income >= INR 15,000",
          ],
          remarks: "Policy eligibility failed.",
          flagging_agents: [],
        },
      },
    ]);

    render(<App />);

    await waitFor(() => {
      const panel = screen.getByTestId("rejection-attribution-panel");
      expect(panel).toHaveTextContent("Loan Eligibility Agent (AGT-006)");
      expect(panel).toHaveTextContent("Monthly income below policy minimum.");
      expect(panel).toHaveTextContent("Missing required document: Bank Statement.");
      expect(panel).toHaveTextContent("Policy eligibility failed.");
      const history = screen.getByTestId("decision-history-panel");
      expect(history).toHaveTextContent("Document Verification Agent");
      expect(history).toHaveTextContent("AGT-004");
      expect(history).toHaveTextContent("AGT-006");
    });
  });
});
