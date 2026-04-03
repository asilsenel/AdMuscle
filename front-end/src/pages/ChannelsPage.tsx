import { useMemo } from "react";
import { Link } from "react-router-dom";

import { useWorkspace } from "../contexts/WorkspaceContext";

const providerCards = [
  { key: "google_ads", label: "Google Ads", provider: "google" as const, icon: "ads_click", copy: "Live OAuth bridge with tenant/client state." },
  { key: "meta_ads", label: "Meta Ads", provider: "meta" as const, icon: "hub", copy: "Backend route is ready if provider env vars are configured." },
  { key: "linkedin_ads", provider: null, label: "LinkedIn Ads", icon: "business_center", copy: "Planned provider." },
  { key: "tiktok_ads", provider: null, label: "TikTok Ads", icon: "music_video", copy: "Planned provider." },
];

export const ChannelsPage = () => {
  const {
    accounts,
    disconnectAccount,
    refreshAccount,
    selectedClient,
    selectedTenant,
    startConnectFlow,
  } = useWorkspace();

  const groupedStatus = useMemo(() => {
    const set = new Set(accounts.filter((item) => item.status === "active").map((item) => item.platform));
    return set;
  }, [accounts]);

  if (!selectedTenant || !selectedClient) {
    return (
      <div className="empty-state">
        <h2>No tenant/client scope selected</h2>
        <p>Open onboarding to create the client record that connected accounts should belong to.</p>
        <Link className="btn btn-primary" to="/onboarding">
          Open onboarding
        </Link>
      </div>
    );
  }

  return (
    <div className="page-stack">
      <section className="section-heading">
        <div>
          <div className="eyebrow">Channel orchestration</div>
          <h2>Connect and manage media accounts</h2>
          <p className="muted-copy">
            Every connected account is written into the selected tenant and client boundary. Refresh and disconnect
            actions call the same backend endpoints already smoke-tested from the terminal.
          </p>
        </div>
      </section>

      <section className="tile-grid">
        {providerCards.map((item) => {
          const isConnected = groupedStatus.has(item.key);
          const disabled = !item.provider;
          return (
            <article className="connect-tile" key={item.key}>
              <div className="connect-tile-head">
                <div className="icon-badge">
                  <span className="material-symbols-outlined">{item.icon}</span>
                </div>
                <div className={`status-led${isConnected ? " is-live" : ""}`} />
              </div>
              <h3>{item.label}</h3>
              <p>{item.copy}</p>
              <div className="connect-footer">
                <span className="connect-state">{isConnected ? "Connected" : disabled ? "Planned" : "Ready to connect"}</span>
                <button
                  className="btn btn-ghost"
                  disabled={disabled}
                  onClick={() => {
                    if (item.provider) {
                      void startConnectFlow(item.provider);
                    }
                  }}
                  type="button"
                >
                  {isConnected ? "Reconnect" : disabled ? "Soon" : "Connect"}
                </button>
              </div>
            </article>
          );
        })}
      </section>

      <section className="panel">
        <div className="panel-kicker">Connected accounts</div>
        <h3>{selectedClient.name}</h3>
        <div className="table-shell">
          <table className="data-table">
            <thead>
              <tr>
                <th>Account</th>
                <th>Platform</th>
                <th>Status</th>
                <th>Token expiry</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {accounts.length === 0 ? (
                <tr>
                  <td colSpan={5}>
                    <div className="empty-inline">
                      <span className="material-symbols-outlined">link</span>
                      <span>No connected accounts yet.</span>
                    </div>
                  </td>
                </tr>
              ) : null}
              {accounts.map((account) => (
                <tr key={account.id}>
                  <td>
                    <strong>{account.platform_account_name || account.platform_account_id}</strong>
                    <span>{account.connection_label || account.platform_account_id}</span>
                  </td>
                  <td>{account.platform.replace("_", " ")}</td>
                  <td>
                    <span className={`badge ${account.status === "active" ? "success" : "warning"}`}>{account.status}</span>
                  </td>
                  <td>{account.token_expires_at ? new Date(account.token_expires_at).toLocaleString() : "N/A"}</td>
                  <td>
                    <div className="inline-actions">
                      <button className="btn btn-inline" onClick={() => void refreshAccount(account.id)} type="button">
                        Refresh
                      </button>
                      <button className="btn btn-inline danger" onClick={() => void disconnectAccount(account.id)} type="button">
                        Disconnect
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
