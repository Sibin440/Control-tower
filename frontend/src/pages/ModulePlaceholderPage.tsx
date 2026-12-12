interface ModulePlaceholderPageProps {
  title: string;
  description: string;
}

export function ModulePlaceholderPage({
  title,
  description,
}: ModulePlaceholderPageProps) {
  return (
    <div className="mx-auto max-w-4xl rounded-xl border border-dashed border-slate-700 bg-slate-900/40 p-8 text-center">
      <span className="inline-block rounded-full bg-slate-800 px-3 py-1 text-xs font-medium text-slate-300">
        Phase 0 Shell Route
      </span>
      <h2 className="mt-3 text-xl font-semibold text-slate-100">{title}</h2>
      <p className="mx-auto mt-2 max-w-lg text-sm text-slate-400">{description}</p>
    </div>
  );
}
