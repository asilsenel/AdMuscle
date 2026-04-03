import { Link } from "react-router-dom";

import { useWorkspace } from "../contexts/WorkspaceContext";

export const RecommendationsPage = () => {
  const { latestAudit, runSimulatedAudit, selectedClient } = useWorkspace();

  return (
    <div className="page-stack">
      <section className="section-heading">
        <div>
          <div className="eyebrow">Strategy layer</div>
          <h2>Recommendations workspace</h2>
          <p className="muted-copy">
            This page turns the latest audit response into a review surface. It will later map directly to Phase 2
            workspace memory and execution drafts.
          </p>
        </div>
        <div className="action-row">
          <button className="btn btn-primary" onClick={() => void runSimulatedAudit()}>
            Refresh simulated audit
          </button>
        </div>
      </section>

      {!selectedClient ? (
        <div className="empty-state">
          <h2>No client selected</h2>
          <p>Pick a tenant/client pair before opening the strategy workspace.</p>
          <Link className="btn btn-primary" to="/onboarding">
            Open onboarding
          </Link>
        </div>
      ) : null}

      <div className="content-grid">
        <article className="panel">
          <div className="panel-kicker">Narrative summary</div>
          <h3>{latestAudit?.summary || "Run a simulated audit to populate this page."}</h3>
          <p className="muted-copy">
            {latestAudit
              ? `Health score ${latestAudit.aggregate_health_score ?? "--"} · Workspace URI ${latestAudit.workspace_uri}`
              : "The recommendation narrative will be derived from Claude Ads outputs and translated into the copilot workspace files."}
          </p>
        </article>

        <article className="panel muted">
          <div className="panel-kicker">Evidence package</div>
          <div className="bullet-list">
            {(latestAudit?.output_files ?? []).map((file) => (
              <div className="bullet-row" key={file.name}>
                <span className="material-symbols-outlined">draft</span>
                <div>
                  <strong>{file.name}</strong>
                  <span>{file.path}</span>
                </div>
              </div>
            ))}
            {!latestAudit ? (
              <div className="empty-inline">
                <span className="material-symbols-outlined">inventory_2</span>
                <span>No audit artifact has been captured yet.</span>
              </div>
            ) : null}
          </div>
        </article>
      </div>
    </div>
  );
};
