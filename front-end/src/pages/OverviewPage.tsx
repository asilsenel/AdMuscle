import { Link } from "react-router-dom";

import { useWorkspace } from "../contexts/WorkspaceContext";

export const OverviewPage = () => {
  const {
    accounts,
    clients,
    isRunningAudit,
    latestAudit,
    runSimulatedAudit,
    selectedClient,
    selectedTenant,
    tenants,
  } = useWorkspace();

  const connectedAccounts = accounts.filter((item) => item.status === "active");
  const healthScore = latestAudit?.aggregate_health_score ?? 0;

  if (!selectedTenant || !selectedClient) {
    return (
      <div className="empty-state">
        <h2>Workspace needs onboarding</h2>
        <p>Create a tenant and client, then connect Google or Meta before using the control tower.</p>
        <Link className="btn btn-primary" to="/onboarding">
          Open onboarding
        </Link>
      </div>
    );
  }

  return (
    <div className="page-stack">
      <section className="hero-grid">
        <div className="hero-copy">
          <div className="eyebrow">Selected client</div>
          <h2>{selectedClient.name}</h2>
          <p>
            {selectedTenant.tenant.name} is currently running with {connectedAccounts.length} active channel
            connection{connectedAccounts.length === 1 ? "" : "s"} and {clients.length} tracked client
            workspace{clients.length === 1 ? "" : "s"}.
          </p>

          <div className="action-row">
            <button className="btn btn-primary" disabled={isRunningAudit} onClick={() => void runSimulatedAudit()}>
              {isRunningAudit ? "Running audit..." : "Run simulated audit"}
            </button>
            <Link className="btn btn-secondary" to="/channels">
              Manage channels
            </Link>
          </div>
        </div>

        <div className="health-panel">
          <div className="health-ring">
            <div className="health-score">{healthScore || "--"}</div>
          </div>
          <div>
            <div className="panel-kicker">Aggregate health</div>
            <h3>{healthScore ? "Measured from latest audit" : "Awaiting first run"}</h3>
            <p className="muted-copy">
              The audit endpoint returns the structured summary, output files, artifacts URI, and workspace URI that
              Phase 2 will reuse.
            </p>
          </div>
        </div>
      </section>

      <section className="metric-grid">
        <article className="metric-card">
          <span className="mini-label">Tenants</span>
          <strong>{tenants.length}</strong>
        </article>
        <article className="metric-card">
          <span className="mini-label">Clients in tenant</span>
          <strong>{clients.length}</strong>
        </article>
        <article className="metric-card">
          <span className="mini-label">Connected accounts</span>
          <strong>{connectedAccounts.length}</strong>
        </article>
        <article className="metric-card">
          <span className="mini-label">Workspace handoff</span>
          <strong>{latestAudit?.workspace_uri ? "Ready" : "Pending"}</strong>
        </article>
      </section>

      <section className="content-grid">
        <article className="panel">
          <div className="panel-kicker">Latest audit summary</div>
          <h3>{latestAudit?.summary || "No audit has been run from the frontend yet."}</h3>
          <p className="muted-copy">
            {latestAudit
              ? `Artifacts: ${latestAudit.artifacts_uri} · Workspace: ${latestAudit.workspace_uri}`
              : "Run a simulated audit to produce backend artifacts, workspace memory, and a portable health score."}
          </p>

          {latestAudit ? (
            <div className="bullet-list">
              {latestAudit.output_files.map((file) => (
                <div className="bullet-row" key={file.name}>
                  <span className="material-symbols-outlined">description</span>
                  <div>
                    <strong>{file.name}</strong>
                    <span>{file.path}</span>
                  </div>
                </div>
              ))}
            </div>
          ) : null}
        </article>

        <article className="panel muted">
          <div className="panel-kicker">Connected channels</div>
          <h3>{connectedAccounts.length ? "Active routes into the workspace" : "No active channels yet"}</h3>
          <div className="stack-list">
            {connectedAccounts.length ? (
              connectedAccounts.map((account) => (
                <div className="list-row" key={account.id}>
                  <div>
                    <strong>{account.platform_account_name || account.platform_account_id}</strong>
                    <span>{account.platform.replace("_", " ")}</span>
                  </div>
                  <span className="badge success">Active</span>
                </div>
              ))
            ) : (
              <div className="empty-inline">
                <span className="material-symbols-outlined">link_off</span>
                <span>Use onboarding or channels to trigger OAuth.</span>
              </div>
            )}
          </div>
        </article>
      </section>
    </div>
  );
};
