import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AgentExecutionDetails } from "../components/AgentExecutionDetails";
import { FraudResults } from "../components/FraudResults";
import { KYCResults } from "../components/KYCResults";
import { RiskBadge } from "../components/RiskBadge";

describe("Phase 5 KYC, Fraud, and Risk Components", () => {
  it("renders RiskBadge levels correctly", () => {
    render(
      <div>
        <RiskBadge level="low" />
        <RiskBadge level="high" />
      </div>
    );
    expect(screen.getByText("Low Risk")).toBeInTheDocument();
    expect(screen.getByText("High Risk")).toBeInTheDocument();
  });

  it("renders masked KYCResults and flags watchlist/human review", () => {
    render(
      <KYCResults
        result={{
          customer_id: 1,
          verified: false,
          high_risk: true,
          risk_level: "critical",
          requires_human_review: true,
          kyc_status: "verified",
          risk_tier: "low",
          watchlist_hit: true,
          aadhaar_valid: true,
          pan_valid: true,
          name_match: true,
          dob_match: true,
          masked_customer: {
            full_name: "Test Customer",
            synthetic_aadhaar: "MASKED-****-4321",
            synthetic_pan: "MASKED-****-1234Z",
            email: "t***@synthetic.local",
          },
          reasons: ["Watchlist match found: WL-SYN-0001"],
          reason: "High-risk KYC or watchlist match requires authorized human review.",
          explanation: "KYC assessment completed with critical risk.",
          shield_validated: true,
          audit_event_ids: [1, 2],
        }}
      />
    );

    const panel = screen.getByTestId("kyc-results-panel");
    expect(panel).toHaveTextContent("MASKED-****-4321");
    expect(panel).toHaveTextContent("Human Review Required");
    expect(panel).toHaveTextContent("WL-SYN-0001");
  });

  it("renders FraudResults and AgentExecutionDetails", () => {
    render(
      <div>
        <FraudResults
          result={{
            claim_id: 15,
            fraud_alert: true,
            fraud_score: 0.88,
            risk_level: "critical",
            signals: ["duplicate_bill"],
            duplicate_bill_detected: true,
            repeated_claims_count: 1,
            amount_outlier: false,
            alert_id: "ALT-998877",
            reasons: ["Invoice INV-DUP-9001 matches another synthetic claim record."],
            explanation: "Fraud screening flagged claim #15.",
            shield_validated: true,
            audit_event_ids: [3, 4],
          }}
        />
        <AgentExecutionDetails
          executions={[
            {
              id: 10,
              sequence_no: 10,
              actor_type: "inter_agent",
              actor_id: "Claims Agent",
              action: "inter_agent:Fraud Check Agent",
              resource_type: "subgraph",
              resource_id: "fraud_workflow_v1",
              decision: "ALLOW",
              details: {},
              created_at: "2026-12-10T06:00:00Z",
            },
          ]}
        />
      </div>
    );

    expect(screen.getByTestId("fraud-results-panel")).toHaveTextContent("duplicate_bill");
    expect(screen.getByTestId("fraud-results-panel")).toHaveTextContent("ALT-998877");
    expect(screen.getByTestId("agent-execution-details")).toHaveTextContent(
      "inter_agent:Fraud Check Agent"
    );
  });
});
