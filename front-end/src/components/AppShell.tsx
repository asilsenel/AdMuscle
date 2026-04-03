import { NavLink, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../contexts/AuthContext";
import { useWorkspace } from "../contexts/WorkspaceContext";

const navigation = [
  { to: "/overview", label: "Overview", icon: "dashboard" },
  { to: "/channels", label: "Channels", icon: "hub" },
  { to: "/recommendations", label: "Recommendations", icon: "auto_awesome" },
  { to: "/approvals", label: "Approval Queue", icon: "checklist_rtl" },
  { to: "/executions", label: "Executions", icon: "play_circle" },
  { to: "/memory", label: "Memory", icon: "memory" },
];

const titles: Record<string, string> = {
  "/overview": "Control Tower",
  "/channels": "Channels Management",
  "/recommendations": "Recommendations Workspace",
  "/approvals": "Approval Queue",
  "/executions": "Executions Log",
  "/memory": "Memory Guardrails",
};

export const AppShell = () => {
  const location = useLocation();
  const { signOut, user } = useAuth();
  const {
    clients,
    error,
    selectedClientId,
    selectedTenantId,
    setSelectedClientId,
    setSelectedTenantId,
    tenants,
  } = useWorkspace();

  const title = titles[location.pathname] ?? "AdMuscle";

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">
            <span className="material-symbols-outlined">analytics</span>
          </div>
          <div>
            <div className="brand-title">AdMuscle</div>
            <div className="brand-caption">Media OS</div>
          </div>
        </div>

        <nav className="nav-stack">
          {navigation.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `nav-item${isActive ? " is-active" : ""}`}
            >
              <span className="material-symbols-outlined">{item.icon}</span>
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <button className="btn btn-primary" onClick={() => void signOut()}>
            Sign out
          </button>
        </div>
      </aside>

      <div className="main-frame">
        <header className="topbar">
          <div>
            <h1 className="topbar-title">{title}</h1>
            <p className="topbar-subtitle">Tenant-aware orchestration across diagnosis, strategy, and execution.</p>
          </div>

          <div className="topbar-actions">
            <label className="select-stack">
              <span className="select-label">Tenant</span>
              <select
                value={selectedTenantId ?? ""}
                onChange={(event) => setSelectedTenantId(event.target.value || null)}
              >
                {tenants.length === 0 ? <option value="">No tenants</option> : null}
                {tenants.map((item) => (
                  <option key={item.tenant.id} value={item.tenant.id}>
                    {item.tenant.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="select-stack">
              <span className="select-label">Client</span>
              <select
                value={selectedClientId ?? ""}
                onChange={(event) => setSelectedClientId(event.target.value || null)}
              >
                {clients.length === 0 ? <option value="">No clients</option> : null}
                {clients.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>

            <div className="user-chip">
              <span className="material-symbols-outlined">shield_person</span>
              <span>{user?.email ?? "Authenticated user"}</span>
            </div>
          </div>
        </header>

        <main className="page-canvas">
          {error ? <div className="alert-banner">{error}</div> : null}
          <Outlet />
        </main>
      </div>
    </div>
  );
};
