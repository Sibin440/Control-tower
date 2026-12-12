import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Lock, Shield, UserCheck } from "lucide-react";
import { authService } from "../api/authService";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { useAuth } from "../context/AuthContext";
import type { OperatorProfile } from "../types/approvals";

export function LoginPage() {
  const { login, isAuthenticated, sessionMessage, loading, user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const explicitFrom = (
    location.state as { from?: { pathname?: string } } | null
  )?.from?.pathname;

  const getRoleLanding = (role?: string) => {
    if (role === "applicant") return "/applicant";
    if (role === "loan_agent") return "/agent-desk";
    if (role === "bank_manager") return "/manager-audit";
    return "/";
  };

  const [username, setUsername] = useState<string>("control.admin");
  const [password, setPassword] = useState<string>("demo-operator");
  const [operators, setOperators] = useState<OperatorProfile[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isAuthenticated) {
      navigate(explicitFrom || getRoleLanding(user?.role), { replace: true });
    }
  }, [isAuthenticated, navigate, explicitFrom, user?.role]);

  useEffect(() => {
    void (async () => {
      try {
        const list = await authService.listOperators();
        setOperators(list);
      } catch {
        // Non-fatal if operators endpoint unreachable during isolated test
      }
    })();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const profile = await login(username, password);
      navigate(explicitFrom || getRoleLanding(profile.role), { replace: true });
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ??
        (err instanceof Error ? err.message : "Authentication failed");
      setError(msg);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4 py-10 text-slate-100">
      <div className="w-full max-w-md space-y-6 rounded-2xl border border-slate-800 bg-slate-900/90 p-7 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-400">
            <Shield className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-white">
              ClaimGuard Control Tower
            </h1>
            <p className="text-xs text-slate-400">
              Sign in with a synthetic operator identity
            </p>
          </div>
        </div>

        {sessionMessage && <ErrorBanner message={sessionMessage} />}
        {error && <ErrorBanner message={error} />}

        <form onSubmit={handleSubmit} className="space-y-4 text-xs">
          <div>
            <label
              htmlFor="login-username"
              className="mb-1.5 block font-medium text-slate-300"
            >
              Operator Username
            </label>
            <input
              id="login-username"
              required
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-slate-100 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="mb-1.5 block font-medium text-slate-300"
            >
              Operator Passcode
            </label>
            <input
              id="login-password"
              required
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-slate-100 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-500 px-4 py-2.5 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            <Lock className="h-3.5 w-3.5" />
            {loading ? "Authenticating..." : "Sign In to Control Tower"}
          </button>
        </form>

        {operators.length > 0 && (
          <div className="border-t border-slate-800 pt-4">
            <p className="mb-2 flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
              <UserCheck className="h-3.5 w-3.5 text-sky-400" />
              Synthetic Operator Accounts (Role-Aware Demo)
            </p>
            <div className="grid grid-cols-2 gap-2">
              {operators.map((op) => (
                <button
                  key={op.username}
                  type="button"
                  onClick={() => setUsername(op.username)}
                  className={`rounded-lg border px-2.5 py-1.5 text-left text-[11px] transition ${
                    username === op.username
                      ? "border-emerald-500/60 bg-emerald-500/10 text-emerald-200"
                      : "border-slate-800 bg-slate-950/70 text-slate-300 hover:border-slate-700"
                  }`}
                >
                  <p className="font-semibold">{op.username}</p>
                  <p className="text-[10px] text-slate-400">{op.role}</p>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
