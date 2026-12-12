import { useCallback, useEffect, useState } from "react";
import { RefreshCw, ScanSearch, Shield } from "lucide-react";
import { securityService } from "../api/securityService";
import { PiiMaskingEvents } from "../components/PiiMaskingEvents";
import { QuarantinedDocuments } from "../components/QuarantinedDocuments";
import { SecurityAlerts } from "../components/SecurityAlerts";
import type { SecurityEvent, ShieldScanResponse } from "../types/security";

export function SecurityCenter() {
  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [quarantined, setQuarantined] = useState<SecurityEvent[]>([]);
  const [piiEvents, setPiiEvents] = useState<SecurityEvent[]>([]);
  const [scanText, setScanText] = useState<string>("");
  const [scanResult, setScanResult] = useState<ShieldScanResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [scanning, setScanning] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadSecurityData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [allEv, quarEv, piiEv] = await Promise.all([
        securityService.listEvents(),
        securityService.listQuarantined(),
        securityService.listPiiEvents(),
      ]);
      setEvents(allEv);
      setQuarantined(quarEv);
      setPiiEvents(piiEv);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load Security Center"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSecurityData();
  }, [loadSecurityData]);

  const handleScan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scanText.trim()) return;
    setScanning(true);
    setError(null);
    try {
      const res = await securityService.scanText(scanText);
      setScanResult(res);
      await loadSecurityData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Security scan failed");
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <Shield className="h-5 w-5 text-emerald-400" />
            Security Shield &amp; Integrity Center
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Prompt-injection &amp; hidden-text quarantine, invisible Unicode
            detection, PII masking, and HMAC replay defense
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadSecurityData()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs text-slate-200 hover:bg-slate-700"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Safe Shield Scanner */}
      <form
        onSubmit={handleScan}
        className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
      >
        <div className="flex items-center gap-2">
          <ScanSearch className="h-4 w-4 text-sky-400" />
          <h3 className="text-sm font-semibold text-white">
            Test Untrusted Content Against Security Shield
          </h3>
        </div>
        <textarea
          rows={2}
          placeholder="Paste untrusted document text to verify prompt injection blocking, invisible Unicode detection, and PII masking..."
          value={scanText}
          onChange={(e) => setScanText(e.target.value)}
          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
        />
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={scanning || !scanText.trim()}
            className="rounded-lg bg-sky-500 px-4 py-1.5 font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            {scanning ? "Scanning..." : "Run Shield Scan"}
          </button>
        </div>

        {scanResult && (
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <p className="font-semibold text-slate-200">
              Result: {scanResult.blocked ? "BLOCKED & QUARANTINED" : "SAFE"} (
              {scanResult.risk_level})
            </p>
            <p className="mt-1 font-mono text-slate-400">
              Masked Preview: {scanResult.sanitized_preview}
            </p>
          </div>
        )}
      </form>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200"
        >
          {error}
        </div>
      )}

      <SecurityAlerts events={events} />
      <QuarantinedDocuments documents={quarantined} />
      <PiiMaskingEvents events={piiEvents} />
    </div>
  );
}
