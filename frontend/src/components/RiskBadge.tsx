import { AlertTriangle, CheckCircle2, ShieldAlert } from "lucide-react";

interface RiskBadgeProps {
  level: string;
  label?: string;
}

export function RiskBadge({ level, label }: RiskBadgeProps) {
  const normalized = level.toLowerCase();
  const config: Record<
    string,
    { classes: string; icon: typeof CheckCircle2; text: string }
  > = {
    low: {
      classes: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
      icon: CheckCircle2,
      text: "Low Risk",
    },
    medium: {
      classes: "border-amber-500/30 bg-amber-500/15 text-amber-300",
      icon: AlertTriangle,
      text: "Medium Risk",
    },
    high: {
      classes: "border-rose-500/40 bg-rose-500/15 text-rose-300",
      icon: ShieldAlert,
      text: "High Risk",
    },
    critical: {
      classes: "border-rose-600/60 bg-rose-600/20 text-rose-200",
      icon: ShieldAlert,
      text: "Critical Risk",
    },
  };

  const style = config[normalized] ?? config.medium;
  const Icon = style.icon;

  return (
    <span
      data-testid="risk-badge"
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${style.classes}`}
    >
      <Icon className="h-3 w-3" />
      {label ?? style.text}
    </span>
  );
}
