import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { claimsService } from "../api/claimsService";
import { loanService } from "../api/loanService";
import { ClaimsPage } from "../pages/ClaimsPage";
import type { ClaimRecord, WorkflowTask } from "../types/claims";

const mockClaims: ClaimRecord[] = [
  {
    id: 10,
    claim_number: "CLM-SYN-00010",
    customer_id: 5,
    policy_id: 5,
    claim_type: "health",
    incident_date: "2026-04-10",
    claimed_amount: 14500,
    approved_amount: null,
    description: "Synthetic hospital reimbursement",
    invoice_number: "INV-SYN-00010",
    provider_name: "Apex Synthetic Care Hospital",
    status: "submitted",
    fraud_flag: false,
    fraud_score: 0.1,
    is_duplicate: false,
    submitted_at: "2026-12-10T06:00:00Z",
  },
];

const mockTask: WorkflowTask = {
  id: 1,
  task_code: "TSK-ABC123",
  thread_id: "clm-thread-tsk-abc123",
  workflow_type: "claims",
  agent_id: 1,
  claim_id: 10,
  customer_id: 5,
  status: "completed",
  current_node: "complete_task",
  payload: { claim_id: 10 },
  result: {
    extracted_claim_data: {
      hospital: "Apex Synthetic Care Hospital",
      bill_number: "INV-SYN-00010",
      amount: 14500,
      date: "2026-04-10",
      policy_id: 5,
      claim_details: "Synthetic hospital reimbursement",
      extraction_source: "deterministic_fallback",
    },
    policy_result: { valid: true, reason: "Policy is active and claim falls within coverage limits." },
    kyc_result: { verified: true, high_risk: false, reason: "Masked KYC validation passed." },
    fraud_result: { fraud_alert: false, fraud_score: 0.1 },
    shield_result: { safe: true, blocked: false, risk_level: "low", findings: [], warnings: [] },
    decision_draft: { outcome: "approve_for_payment", payable_amount: 14000 },
    payment_request: { tx_reference: "SIM-PAY-999111", amount: 14000, executed: true },
    errors: [],
    audit_event_ids: [1, 2, 3],
  },
  created_by: "claims.analyst",
  created_at: "2026-12-10T06:00:00Z",
  updated_at: "2026-12-10T06:01:00Z",
};

describe("ClaimsPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(claimsService, "listClaims").mockResolvedValue(mockClaims);
    vi.spyOn(claimsService, "listTasks").mockResolvedValue([mockTask]);
    vi.spyOn(claimsService, "listApprovals").mockResolvedValue([]);
  });

  it("renders synthetic claims, workflow task status, and extracted claim details", async () => {
    render(
      <MemoryRouter>
        <ClaimsPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getAllByText(/TSK-ABC123/i).length).toBeGreaterThan(0);
    });

    expect(screen.getAllByText(/stage: complete_task/i).length).toBeGreaterThan(0);
    expect(screen.getByTestId("claim-details-panel")).toHaveTextContent("INV-SYN-00010");
    expect(screen.getByTestId("claim-details-panel")).toHaveTextContent("SIM-PAY-999111");
  });

  it("submits selected synthetic claim and fetches created task", async () => {
    const submitSpy = vi
      .spyOn(claimsService, "submitSyntheticClaim")
      .mockResolvedValue({
        task_id: 1,
        task_code: "TSK-ABC123",
        thread_id: "clm-thread-tsk-abc123",
        claim_id: 10,
        status: "running",
        message: "Claim submitted to Claims LangGraph workflow.",
      });
    vi.spyOn(claimsService, "getTask").mockResolvedValue(mockTask);

    render(
      <MemoryRouter>
        <ClaimsPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/CLM-SYN-00010/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Submit Claim Workflow/i }));

    await waitFor(() => {
      expect(submitSpy).toHaveBeenCalledWith(
        expect.objectContaining({ claim_id: 10, officer_id: "claims.analyst" })
      );
    });
  });

  it("switches to Bank Loan Reviews tab and displays rejected loan details and responsible agent", async () => {
    vi.spyOn(loanService, "listApplications").mockResolvedValue([
      {
        id: 22,
        application_number: "LN-2026-1B255C",
        customer_id: null,
        applicant_name: "Muthukumaran G S",
        applicant_email: "muthu@bank.synthetic.local",
        applicant_phone: "+91-9000011111",
        masked_pan: "MASKED-****-1234",
        masked_aadhaar: "MASKED-****-5678",
        employment_type: "salaried",
        monthly_income: 25000,
        existing_emi: 5000,
        bank_branch: "HDFC Retail Lending Desk",
        loan_type: "personal_loan",
        requested_amount: 500000,
        tenure_months: 36,
        purpose: "Personal loan",
        submitted_documents: ["PAN", "Aadhaar", "Salary Slip", "Bank Statement"],
        proposed_emi: 17150,
        dti_ratio: 0.886,
        status: "rejected",
        decision_history: [
          {
            step: 1,
            timestamp: "2026-12-11T09:20:00Z",
            agent_id: "AGT-006",
            agent_name: "Loan Eligibility Agent",
            stage: "evaluate_eligibility",
            outcome: "REJECTED",
            reason: "DTI ratio 88.6% exceeds hard policy cap 70%.",
            failed_conditions: ["DTI ratio 88.6% exceeds hard cap 70%."],
            remarks: "Hard policy cap exceeded.",
          },
        ],
        rejection_attribution: {
          is_rejected_or_flagged: true,
          severity: "rejected",
          responsible_agent_id: "AGT-006",
          responsible_agent_name: "Loan Eligibility Agent",
          stage: "evaluate_eligibility",
          rejection_reason: "DTI ratio 88.6% exceeds hard policy cap 70%.",
          failed_validation_conditions: ["DTI ratio 88.6% exceeds hard cap 70%."],
          remarks: "Hard policy cap exceeded.",
          flagging_agents: [],
        },
        task_id: 22,
        thread_id: "loan-thread-22",
        created_by: "loan.applicant",
        created_at: "2026-12-11T09:20:00Z",
      },
    ]);

    render(
      <MemoryRouter>
        <ClaimsPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Bank Loan Reviews \(1\)/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Bank Loan Reviews \(1\)/i }));

    await waitFor(() => {
      expect(screen.getByTestId("claims-loan-reviews-tab")).toHaveTextContent("Muthukumaran G S");
      expect(screen.getByTestId("rejection-attribution-panel")).toHaveTextContent("Loan Eligibility Agent (AGT-006)");
      expect(screen.getByTestId("rejection-attribution-panel")).toHaveTextContent("DTI ratio 88.6% exceeds hard policy cap 70%.");
      expect(screen.getByTestId("decision-history-panel")).toHaveTextContent("AGT-006");
    });
  });
});
