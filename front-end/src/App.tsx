import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";

import { AppShell } from "./components/AppShell";
import { useAuth } from "./contexts/AuthContext";
import { useWorkspace } from "./contexts/WorkspaceContext";
import { ApprovalQueuePage } from "./pages/ApprovalQueuePage";
import { ChannelsPage } from "./pages/ChannelsPage";
import { ExecutionsPage } from "./pages/ExecutionsPage";
import { GoogleCallbackPage } from "./pages/GoogleCallbackPage";
import { LoginPage } from "./pages/LoginPage";
import { MemoryPage } from "./pages/MemoryPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { OverviewPage } from "./pages/OverviewPage";
import { RecommendationsPage } from "./pages/RecommendationsPage";

const ProtectedLayout = () => {
  const { loading, session } = useAuth();

  if (loading) {
    return (
      <div className="splash-screen">
        <div className="glass-card splash-card">
          <div className="status-led is-live large" />
          <h2>Loading workspace</h2>
          <p className="muted-copy">Hydrating the authenticated tenant context from Supabase.</p>
        </div>
      </div>
    );
  }

  if (!session) {
    return <Navigate to="/login" replace />;
  }

  return <Outlet />;
};

const HomeRedirect = () => {
  const { loading } = useAuth();
  const { isBootstrapping, selectedClient, selectedTenant, tenants } = useWorkspace();

  if (loading || isBootstrapping) {
    return (
      <div className="splash-screen">
        <div className="glass-card splash-card">
          <div className="status-led is-live large" />
          <h2>Loading workspace</h2>
          <p className="muted-copy">Resolving tenant memberships and client scope.</p>
        </div>
      </div>
    );
  }

  const shouldOnboard = tenants.length === 0 || !selectedTenant || !selectedClient;
  return <Navigate to={shouldOnboard ? "/onboarding" : "/overview"} replace />;
};

export const App = () => (
  <BrowserRouter>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedLayout />}>
        <Route index element={<HomeRedirect />} />
        <Route path="/onboarding" element={<OnboardingPage />} />
        <Route path="/integrations/google/callback" element={<GoogleCallbackPage />} />
        <Route element={<AppShell />}>
          <Route path="/overview" element={<OverviewPage />} />
          <Route path="/channels" element={<ChannelsPage />} />
          <Route path="/recommendations" element={<RecommendationsPage />} />
          <Route path="/approvals" element={<ApprovalQueuePage />} />
          <Route path="/executions" element={<ExecutionsPage />} />
          <Route path="/memory" element={<MemoryPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  </BrowserRouter>
);
