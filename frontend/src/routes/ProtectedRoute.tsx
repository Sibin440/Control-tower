import { Navigate, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { ShieldAlert } from "lucide-react";
import { useAuth } from "../context/AuthContext";

interface ProtectedRouteProps {
  children: ReactNode;
  requireApprover?: boolean;
  requireAdmin?: boolean;
}

export function ProtectedRoute({
  children,
  requireApprover = false,
  requireAdmin = false,
}: ProtectedRouteProps) {
  const { isAuthenticated, user } = useAuth();
  const location = useLocation();

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (requireAdmin && !(user?.is_admin || user?.role === "admin")) {
    return (
      <div className="mx-auto max-w-lg rounded-xl border border-rose-500/40 bg-rose-950/20 p-6 text-center text-xs text-rose-200">
        <ShieldAlert className="mx-auto h-6 w-6 text-rose-400" />
        <p className="mt-2 font-semibold">Administrator Access Required</p>
      </div>
    );
  }

  if (requireApprover && !user?.can_approve) {
    return (
      <div className="mx-auto max-w-lg rounded-xl border border-amber-500/40 bg-amber-950/20 p-6 text-center text-xs text-amber-200">
        <ShieldAlert className="mx-auto h-6 w-6 text-amber-400" />
        <p className="mt-2 font-semibold">Approver Authorization Required</p>
      </div>
    );
  }

  return <>{children}</>;
}
