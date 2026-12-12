import { FileWarning } from "lucide-react";
import type { SecurityEvent } from "../types/security";

interface QuarantinedDocumentsProps {
  documents: SecurityEvent[];
}

export function QuarantinedDocuments({ documents }: QuarantinedDocumentsProps) {
  return (
    <section
      aria-label="Quarantined Documents"
      data-testid="quarantined-docs-panel"
      className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 text-xs"
    >
      <div className="mb-3 flex items-center gap-2">
        <FileWarning className="h-4 w-4 text-amber-400" />
        <h3 className="text-sm font-semibold text-white">
          Quarantined Documents ({documents.length})
        </h3>
      </div>

      {documents.length === 0 ? (
        <p className="text-slate-400">No documents are currently quarantined.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-800 text-left">
            <thead className="text-[10px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="py-2 pr-3">Source</th>
                <th className="py-2 pr-3">Alert Type</th>
                <th className="py-2 pr-3">Task</th>
                <th className="py-2 pr-3">Document Status</th>
                <th className="py-2 pr-3">Quarantine Status</th>
                <th className="py-2 pr-3">Detection Reasons</th>
                <th className="py-2">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {documents.map((doc) => (
                <tr key={doc.id}>
                  <td className="py-2.5 pr-3 font-mono text-slate-200">
                    {doc.source_name}
                  </td>
                  <td className="py-2.5 pr-3 text-rose-300">{doc.alert_type}</td>
                  <td className="py-2.5 pr-3 text-slate-300">
                    {doc.task_id ? `#${doc.task_id}` : "—"}
                  </td>
                  <td className="py-2.5 pr-3 text-slate-300">
                    {doc.document_status}
                  </td>
                  <td className="py-2.5 pr-3">
                    <span className="rounded-full bg-rose-500/20 px-2 py-0.5 text-[10px] font-semibold uppercase text-rose-200">
                      {doc.quarantine_status}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 text-slate-300">
                    {doc.detection_reasons.join("; ")}
                  </td>
                  <td className="py-2.5 font-mono text-[10px] text-slate-400">
                    {new Date(doc.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
