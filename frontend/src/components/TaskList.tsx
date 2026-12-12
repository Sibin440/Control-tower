import { ExternalLink, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import type { WorkflowTask } from "../types/claims";
import { TaskStatus } from "./TaskStatus";

interface TaskListProps {
  tasks: WorkflowTask[];
  selectedTaskId: number | null;
  loading: boolean;
  onSelectTask: (task: WorkflowTask) => void;
  onRefresh: () => void;
}

export function TaskList({
  tasks,
  selectedTaskId,
  loading,
  onSelectTask,
  onRefresh,
}: TaskListProps) {
  return (
    <section
      aria-label="Workflow Tasks"
      className="rounded-xl border border-slate-800 bg-slate-900/70 p-4"
    >
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-white">
          Claims Workflow Tasks ({tasks.length})
        </h3>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
        >
          <RefreshCw className={`h-3 w-3 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {tasks.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-800 p-6 text-center text-xs text-slate-400">
          No workflow tasks yet. Submit a synthetic or PDF claim above to start a
          LangGraph execution.
        </div>
      ) : (
        <div className="space-y-2.5">
          {tasks.map((task) => {
            const isSelected = selectedTaskId === task.id;
            return (
              <div
                key={task.id}
                data-testid={`task-row-${task.id}`}
                className={`rounded-lg border p-3 transition ${
                  isSelected
                    ? "border-emerald-500/60 bg-emerald-950/20"
                    : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold text-slate-100">
                      {task.task_code}{" "}
                      <span className="font-normal text-slate-400">
                        (Claim #{task.claim_id ?? "N/A"})
                      </span>
                    </p>
                    <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                      thread: {task.thread_id}
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    {task.claim_id && (
                      <Link
                        to={`/claims/${task.claim_id}`}
                        className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20"
                      >
                        Claim #{task.claim_id}
                      </Link>
                    )}
                    <button
                      type="button"
                      onClick={() => onSelectTask(task)}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                    >
                      Inspect Claim Details
                      <ExternalLink className="h-3 w-3" />
                    </button>
                  </div>
                </div>

                <div className="mt-2.5">
                  <TaskStatus status={task.status} currentNode={task.current_node} />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
