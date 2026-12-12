import { XCircle } from "lucide-react";

interface ErrorBannerProps {
  message: string;
}

export function ErrorBanner({ message }: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200"
    >
      <XCircle className="h-4 w-4 shrink-0 text-rose-400" />
      <span>{message}</span>
    </div>
  );
}
