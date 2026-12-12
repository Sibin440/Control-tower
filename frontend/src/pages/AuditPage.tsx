import { useCallback, useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { auditService } from "../api/auditService";
import { claimsService } from "../api/claimsService";
import { AuditEventDetails } from "../components/AuditEventDetails";
import { AuditTimeline } from "../components/AuditTimeline";
import { AuditVerification } from "../components/AuditVerification";
import { WorkflowReplay } from "../components/WorkflowReplay";
import type {
  AuditEvent,
  AuditVerificationResult,
  WorkflowReplayResponse,
} from "../types/audit";
import type { WorkflowTask } from "../types/claims";

export function AuditPage() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [selectedEvent, setSelectedEvent] = useState<AuditEvent | null>(null);
  const [verification, setVerification] =
    useState<AuditVerificationResult | null>(null);
  const [tasks, setTasks] = useState<WorkflowTask[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState<string>("");
  const [replay, setReplay] = useState<WorkflowReplayResponse | null>(null);

  const [verifying, setVerifying] = useState<boolean>(false);
  const [replaying, setReplaying] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    setError(null);
    try {
      const [evRows, verifyRes, taskRows] = await Promise.all([
        auditService.listEvents({ limit: 100 }),
        auditService.verifyChain(),
        claimsService.listTasks(),
      ]);
      setEvents(evRows);
      setVerification(verifyRes);
      setTasks(taskRows);
      if (evRows.length > 0 && !selectedEvent) {
        setSelectedEvent(evRows[0]);
      }
      if (taskRows.length > 0 && !selectedThreadId) {
        setSelectedThreadId(taskRows[0].thread_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit data");
    }
  }, [selectedEvent, selectedThreadId]);

  useEffect(() => {
    void loadInitial();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleVerifyChain = async () => {
    setVerifying(true);
    setError(null);
    try {
      const res = await auditService.verifyChain();
      setVerification(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setVerifying(false);
    }
  };

  const handleReplay = async (threadId: string) => {
    if (!threadId) return;
    setReplaying(true);
    setError(null);
    try {
      const data = await auditService.replayThread(threadId);
      setReplay(data);
      setEvents(data.events);
      if (data.events.length > 0) {
        setSelectedEvent(data.events[0]);
      }
      setVerification(data.chain_verification);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay failed");
    } finally {
      setReplaying(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div>
        <h2 className="flex items-center gap-2 text-xl font-bold text-white">
          <ShieldCheck className="h-5 w-5 text-emerald-400" />
          Black Box Recorder &amp; Audit Replay
        </h2>
        <p className="mt-0.5 text-xs text-slate-400">
          SHA-256 tamper-evident ledger, pre-execution Checkpoint records, and
          side-effect-free workflow replay
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200"
        >
          {error}
        </div>
      )}

      <AuditVerification
        verification={verification}
        verifying={verifying}
        onVerify={() => void handleVerifyChain()}
      />

      <WorkflowReplay
        tasks={tasks}
        selectedThreadId={selectedThreadId}
        replay={replay}
        loading={replaying}
        onSelectThread={setSelectedThreadId}
        onReplay={(tid) => void handleReplay(tid)}
      />

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-2">
          <AuditTimeline
            events={events}
            selectedEventId={selectedEvent?.id ?? null}
            onSelectEvent={setSelectedEvent}
          />
        </div>
        <div className="lg:col-span-3">
          <AuditEventDetails event={selectedEvent} />
        </div>
      </div>
    </div>
  );
}
