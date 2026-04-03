import { useWorkspace } from "../contexts/WorkspaceContext";

export const ExecutionsPage = () => {
  const { latestAudit } = useWorkspace();

  const rows = latestAudit
    ? [
        {
          id: latestAudit.audit_run_id,
          name: "Claude Ads simulated audit",
          platform: "google",
          status: latestAudit.status,
          timestamp: new Date().toLocaleString(),
          verifier: "Frontend trigger",
        },
      ]
    : [];

  return (
    <div className="page-stack">
      <section className="section-heading">
        <div>
          <div className="eyebrow">Execution telemetry</div>
          <h2>Executions log</h2>
          <p className="muted-copy">
            This is the operational ledger surface for work produced by audit and operator services.
          </p>
        </div>
      </section>

      <section className="panel">
        <div className="table-shell">
          <table className="data-table">
            <thead>
              <tr>
                <th>Execution ID</th>
                <th>Action</th>
                <th>Platform</th>
                <th>Status</th>
                <th>Timestamp</th>
                <th>Verifier</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={6}>
                    <div className="empty-inline">
                      <span className="material-symbols-outlined">play_circle</span>
                      <span>No frontend-triggered executions yet.</span>
                    </div>
                  </td>
                </tr>
              ) : null}
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>{row.id}</td>
                  <td>{row.name}</td>
                  <td>{row.platform}</td>
                  <td>
                    <span className="badge success">{row.status}</span>
                  </td>
                  <td>{row.timestamp}</td>
                  <td>{row.verifier}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
