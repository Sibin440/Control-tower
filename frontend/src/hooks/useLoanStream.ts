import { useCallback, useEffect, useState } from "react";
import { loanService, type LoanApplication } from "../api/loanService";

export function useLoanStream(options?: {
  applicantUsername?: string;
  workflowMode?: string;
}) {
  const [applications, setApplications] = useState<LoanApplication[]>([]);
  const [connected, setConnected] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const applicantUsername = options?.applicantUsername;
  const workflowMode = options?.workflowMode;

  const refresh = useCallback(async () => {
    try {
      const rows = await loanService.listApplications({
        applicant_username: applicantUsername,
        workflow_mode: workflowMode,
      });
      setApplications(rows);
      setLastUpdated(new Date().toISOString());
      setError(null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load loan applications"
      );
    } finally {
      setLoading(false);
    }
  }, [applicantUsername, workflowMode]);

  useEffect(() => {
    void refresh();

    if (typeof EventSource === "undefined") {
      return;
    }

    const es = new EventSource(loanService.getLoanStreamUrl(applicantUsername));

    es.onopen = () => {
      setConnected(true);
    };

    es.addEventListener("loan_update", () => {
      void refresh();
    });

    es.onerror = () => {
      setConnected(false);
    };

    return () => {
      es.close();
    };
  }, [applicantUsername, refresh]);

  return {
    applications,
    connected,
    loading,
    error,
    lastUpdated,
    refresh,
  };
}
