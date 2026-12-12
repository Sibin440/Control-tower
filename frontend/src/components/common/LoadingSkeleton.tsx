interface LoadingSkeletonProps {
  rows?: number;
}

export function LoadingSkeleton({ rows = 3 }: LoadingSkeletonProps) {
  return (
    <div
      role="status"
      aria-label="Loading"
      className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5"
    >
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="h-4 w-full animate-pulse rounded bg-slate-800/80"
        />
      ))}
    </div>
  );
}
