import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  Bot,
  Brain,
  CheckSquare,
  ClipboardCheck,
  FileText,
  Landmark,
  LayoutDashboard,
  LogOut,
  Menu,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  UserCheck,
  UserCircle,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const OPERATOR_ROLES = [
  "admin",
  "claims_analyst",
  "kyc_officer",
  "fraud_reviewer",
  "claims_approver",
  "compliance_officer",
];

const navItems: Array<{
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  end: boolean;
  roles: string[] | null;
}> = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true, roles: OPERATOR_ROLES },
  {
    to: "/applicant",
    label: "Applicant Portal",
    icon: UserCircle,
    end: false,
    roles: ["applicant", "admin"],
  },
  {
    to: "/agent-desk",
    label: "Agent Verification Desk",
    icon: ClipboardCheck,
    end: false,
    roles: ["loan_agent", "admin"],
  },
  {
    to: "/manager-audit",
    label: "Manager Audit Desk",
    icon: ShieldCheck,
    end: false,
    roles: ["bank_manager", "admin"],
  },
  { to: "/loans", label: "Loan Applications", icon: Landmark, end: false, roles: OPERATOR_ROLES },
  { to: "/agents", label: "Agent Directory", icon: Bot, end: false, roles: OPERATOR_ROLES },
  { to: "/claims", label: "Claims & Loan Desk", icon: FileText, end: false, roles: OPERATOR_ROLES },
  { to: "/kyc", label: "KYC Validation", icon: UserCheck, end: false, roles: OPERATOR_ROLES },
  {
    to: "/approvals",
    label: "Human Approvals",
    icon: CheckSquare,
    end: false,
    roles: OPERATOR_ROLES,
  },
  {
    to: "/activity",
    label: "Activity Monitor",
    icon: Activity,
    end: false,
    roles: OPERATOR_ROLES,
  },
  {
    to: "/security",
    label: "Security Shield",
    icon: ShieldAlert,
    end: false,
    roles: OPERATOR_ROLES,
  },
  {
    to: "/audit",
    label: "Black Box Audit",
    icon: ShieldCheck,
    end: false,
    roles: [...OPERATOR_ROLES, "bank_manager"],
  },
  { to: "/memory", label: "Memory Monitor", icon: Brain, end: false, roles: OPERATOR_ROLES },
  {
    to: "/policy",
    label: "Policy Rules",
    icon: Sliders,
    end: false,
    roles: [...OPERATOR_ROLES, "loan_agent", "bank_manager"],
  },
];

export function DashboardLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  const visibleItems = navItems.filter(
    (item) => !item.roles || (user && item.roles.includes(user.role))
  );

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-800 bg-slate-900/60 md:flex md:flex-col">
        <div className="flex items-center gap-2.5 border-b border-slate-800 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400">
            <Shield className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-white">
              LoanGuard
            </p>
            <p className="text-[11px] text-slate-400">Bank Loan Control Tower</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3" aria-label="Primary Navigation">
          {visibleItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                    isActive
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                  }`
                }
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-4 text-xs text-slate-400">
          <p className="font-medium text-slate-300">
            {user?.username ?? "Operator"}
          </p>
          <p className="mt-0.5 text-[11px] text-slate-400">
            {user?.role ?? "guest"} • {user?.team ?? "Control Tower"}
          </p>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/60"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-50 flex w-64 flex-col border-r border-slate-800 bg-slate-900">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-4">
              <div className="flex items-center gap-2">
                <Shield className="h-5 w-5 text-emerald-400" />
                <span className="text-sm font-bold text-white">ClaimGuard</span>
              </div>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileOpen(false)}
                className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 p-3" aria-label="Mobile Navigation">
              {visibleItems.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium ${
                        isActive
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </NavLink>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/40 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate-800 p-1.5 text-slate-300 hover:bg-slate-800 md:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <h1 className="text-base font-semibold text-white sm:text-lg">
                ClaimGuard Control Tower
              </h1>
              <p className="text-xs text-slate-400">
                Governed Multi-Agent Operations • Synthetic Environment
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {user && (
              <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
                {user.username} ({user.role})
              </span>
            )}
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
