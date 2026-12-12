import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { ActivityMonitorPage } from "../pages/ActivityMonitorPage";
import { AgentDashboardPage } from "../pages/AgentDashboardPage";
import { AgentDirectoryPage } from "../pages/AgentDirectoryPage";
import { ApplicantDashboardPage } from "../pages/ApplicantDashboardPage";
import { ApprovalsPage } from "../pages/ApprovalsPage";
import { AuditPage } from "../pages/AuditPage";
import { ClaimDetailsPage } from "../pages/ClaimDetailsPage";
import { ClaimsPage } from "../pages/ClaimsPage";
import { KYCPage } from "../pages/KYCPage";
import { LoginPage } from "../pages/LoginPage";
import { LoansPage } from "../pages/LoansPage";
import { ManagerDashboardPage } from "../pages/ManagerDashboardPage";
import { MemoryPage } from "../pages/MemoryPage";
import { OverviewPage } from "../pages/OverviewPage";
import { PolicyPage } from "../pages/PolicyPage";
import { SecurityCenterPage } from "../pages/SecurityCenterPage";
import { useAuth } from "../context/AuthContext";
import { ProtectedRoute } from "./ProtectedRoute";

function RoleHomeRedirect() {
  const { user } = useAuth();
  if (user?.role === "applicant") return <Navigate to="/applicant" replace />;
  if (user?.role === "loan_agent") return <Navigate to="/agent-desk" replace />;
  if (user?.role === "bank_manager") return <Navigate to="/manager-audit" replace />;
  return <OverviewPage />;
}

export function AppRoutes() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <DashboardLayout />
            </ProtectedRoute>
          }
        >
          <Route index element={<RoleHomeRedirect />} />
          <Route path="applicant" element={<ApplicantDashboardPage />} />
          <Route path="agent-desk" element={<AgentDashboardPage />} />
          <Route path="manager-audit" element={<ManagerDashboardPage />} />
          <Route path="agents" element={<AgentDirectoryPage />} />
          <Route path="loans" element={<LoansPage />} />
          <Route path="claims" element={<ClaimsPage />} />
          <Route path="claims/:claimId" element={<ClaimDetailsPage />} />
          <Route path="kyc" element={<KYCPage />} />
          <Route path="approvals" element={<ApprovalsPage />} />
          <Route path="activity" element={<ActivityMonitorPage />} />
          <Route path="security" element={<SecurityCenterPage />} />
          <Route path="audit" element={<AuditPage />} />
          <Route path="memory" element={<MemoryPage />} />
          <Route path="policy" element={<PolicyPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
