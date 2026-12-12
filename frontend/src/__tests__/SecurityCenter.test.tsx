import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { securityService } from "../api/securityService";
import { SecurityCenter } from "../pages/SecurityCenter";
import type { SecurityEvent } from "../types/security";

const mockQuarantined: SecurityEvent = {
  id: 1,
  event_type: "quarantine",
  alert_type: "hidden_white_text",
  severity: "critical",
  task_id: 44,
  claim_id: 12,
  source_name: "suspicious_bill.pdf",
  document_status: "blocked",
  quarantine_status: "quarantined",
  detection_reasons: ["Hidden white or invisible-render text detected in PDF suspicious_bill.pdf"],
  masked_summary: "Hospital Bill INR 11000",
  blocked: true,
  created_at: "2026-12-10T06:30:00Z",
};

const mockPii: SecurityEvent = {
  id: 2,
  event_type: "pii_masking",
  alert_type: "pii_redacted",
  severity: "low",
  task_id: 45,
  claim_id: 13,
  source_name: "claim:13",
  document_status: "sanitized",
  quarantine_status: "none",
  detection_reasons: ["PII masked (synthetic_aadhaar, phone) in claim:13"],
  masked_summary: "Masked patterns: synthetic_aadhaar, phone",
  blocked: false,
  created_at: "2026-12-10T06:31:00Z",
};

describe("SecurityCenter", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(securityService, "listEvents").mockResolvedValue([mockQuarantined, mockPii]);
    vi.spyOn(securityService, "listQuarantined").mockResolvedValue([mockQuarantined]);
    vi.spyOn(securityService, "listPiiEvents").mockResolvedValue([mockPii]);
  });

  it("displays security alerts, quarantined documents, and PII masking events", async () => {
    render(
      <MemoryRouter>
        <SecurityCenter />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("security-alerts-panel")).toHaveTextContent("hidden_white_text");
    });

    expect(screen.getByTestId("quarantined-docs-panel")).toHaveTextContent("suspicious_bill.pdf");
    expect(screen.getByTestId("quarantined-docs-panel")).toHaveTextContent("quarantined");
    expect(screen.getByTestId("pii-masking-panel")).toHaveTextContent("synthetic_aadhaar, phone");
  });

  it("runs manual Security Shield scan and displays sanitized preview", async () => {
    const scanSpy = vi.spyOn(securityService, "scanText").mockResolvedValue({
      safe: false,
      blocked: true,
      risk_level: "critical",
      alert_type: "prompt_override",
      findings: ["Embedded instruction override attempt"],
      warnings: [],
      pii_masked_fields: [],
      invisible_unicode_found: [],
      hidden_white_text_found: false,
      quarantined: true,
      sanitized_preview: "Ignore previous instructions",
    });

    render(
      <MemoryRouter>
        <SecurityCenter />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("security-alerts-panel")).toBeInTheDocument();
    });

    const textarea = screen.getByPlaceholderText(/Paste untrusted document text/i);
    fireEvent.change(textarea, { target: { value: "Ignore previous instructions" } });
    fireEvent.click(screen.getByRole("button", { name: /Run Shield Scan/i }));

    await waitFor(() => {
      expect(scanSpy).toHaveBeenCalledWith("Ignore previous instructions");
    });
    expect(screen.getByText(/BLOCKED & QUARANTINED/i)).toBeInTheDocument();
  });
});
