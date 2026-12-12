import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, FileText } from "lucide-react";
import { claimService, type ClaimDetailBundle } from "../api/claimService";
import { ClaimDetails } from "../components/claims";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";

export function ClaimDetailsPage() {
  const { claimId } = useParams<{ claimId: string }>();
  const [bundle, setBundle] = useState<ClaimDetailBundle | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!claimId) return;
    void (async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await claimService.getClaimDetail(Number(claimId));
        setBundle(data);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load claim details"
        );
      } finally {
        setLoading(false);
      }
    })();
  }, [claimId]);

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <Link
        to="/claims"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-400 hover:text-emerald-300"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Claims Management
      </Link>

      {error && <ErrorBanner message={error} />}
      {loading && <LoadingSkeleton rows={5} />}

      {bundle && (
        <div className="space-y-5">
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-emerald-400" />
                <h2 className="text-base font-bold text-white">
                  {bundle.claim.claim_number} — {bundle.claim.provider_name}
                </h2>
              </div>
              <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-[11px] font-semibold uppercase text-slate-200">
                {bundle.claim.status}
              </span>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <div>
                <span className="text-slate-400">Invoice:</span>{" "}
                <span className="font-mono text-slate-100">
                  {bundle.claim.invoice_number}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Claimed Amount:</span>{" "}
                <span className="font-semibold text-emerald-300">
                  INR {bundle.claim.claimed_amount.toLocaleString()}
                </span>
              </div>
              <div>
                <span className="text-slate-400">Incident Date:</span>{" "}
                <span className="text-slate-100">
                  {bundle.claim.incident_date}
                </span>
              </div>
            </div>
          </div>

          <ClaimDetails
            task={bundle.latest_task}
            pendingApproval={
              bundle.approvals.find((a) => a.status === "pending") ?? null
            }
            actionLoading={false}
            onApprove={() => {}}
            onReject={() => {}}
          />
        </div>
      )}
    </div>
  );
}
