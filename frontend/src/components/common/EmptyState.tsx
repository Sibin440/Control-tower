import { Inbox } from "lucide-react";

interface EmptyStateProps {
  title: string;
  description: string;
}

export function EmptyState({ title, description }: EmptyStateProps) {
  return (
    <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
      <Inbox className="mx-auto h-7 w-7 text-slate-500" />
      <h3 className="mt-2.5 text-sm font-semibold text-slate-200">{title}</h3>
      <p className="mx-auto mt-1 max-w-md text-xs text-slate-400">
        {description}
      </p>
    </div>
  );
}
