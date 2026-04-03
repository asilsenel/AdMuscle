import { FormEvent, useMemo, useState } from "react";
import { Link, Navigate } from "react-router-dom";

import { useWorkspace } from "../contexts/WorkspaceContext";

const slugify = (value: string) =>
  value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/(^-|-$)/g, "");

export const OnboardingPage = () => {
  const {
    accounts,
    createClient,
    createTenant,
    error,
    selectedClient,
    selectedTenant,
    startConnectFlow,
    tenants,
  } = useWorkspace();

  const [tenantName, setTenantName] = useState("");
  const [clientName, setClientName] = useState("");
  const [industry, setIndustry] = useState("");
  const [businessType, setBusinessType] = useState("agency-client");
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const accountStatus = useMemo(() => {
    const map = new Map<string, string>();
    for (const account of accounts) {
      if (account.status === "active") {
        map.set(account.platform, account.platform_account_name || "Connected");
      }
    }
    return map;
  }, [accounts]);

  if (selectedTenant && selectedClient && accounts.some((item) => item.status === "active")) {
    return <Navigate to="/overview" replace />;
  }

  const submitTenant = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    setIsSubmitting(true);
    try {
      await createTenant({
        name: tenantName,
        slug: slugify(tenantName),
      });
      setTenantName("");
    } catch (tenantError) {
      setFormError(tenantError instanceof Error ? tenantError.message : "Tenant creation failed.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const submitClient = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    setIsSubmitting(true);
    try {
      await createClient({
        name: clientName,
        clientKey: slugify(clientName),
        industry,
        businessType,
        activePlatforms: ["google"],
      });
      setClientName("");
      setIndustry("");
    } catch (clientError) {
      setFormError(clientError instanceof Error ? clientError.message : "Client creation failed.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="onboarding-shell">
      <header className="onboarding-topbar">
        <div className="brand-inline">
          <span className="brand-wordmark">AdMuscle</span>
          <span className="brand-pill">Media OS</span>
        </div>
        <Link className="text-link" to="/login">
          Save &amp; Exit
        </Link>
      </header>

      <div className="stepper">
        {["Welcome", "Workspace", "Connect", "Accounts", "Launch"].map((label, index) => (
          <div className="step" key={label}>
            <div className={`step-circle${index < 3 ? " is-active" : ""}`}>{index + 1}</div>
            <span>{label}</span>
          </div>
        ))}
      </div>

      <div className="onboarding-grid">
        <section className="onboarding-copy">
          <div className="eyebrow">Precision onboarding</div>
          <h1>
            Welcome to <span>AdMuscle</span>
          </h1>
          <p>
            Create or select the agency workspace, bind a client record, then trigger OAuth from the exact
            tenant/client context that the backend persists.
          </p>

          <div className="stacked-panel">
            <div className="panel">
              <div className="panel-kicker">1. Workspace</div>
              <h3>{selectedTenant ? selectedTenant.tenant.name : "Create your first tenant"}</h3>
              <p className="muted-copy">
                {selectedTenant
                  ? `Current role: ${selectedTenant.role}. You can now add clients under this workspace.`
                  : "Tenants represent agencies or operating workspaces. A single user can belong to more than one."}
              </p>

              {!selectedTenant ? (
                <form className="form-stack" onSubmit={submitTenant}>
                  <label>
                    <span>Workspace name</span>
                    <input
                      value={tenantName}
                      onChange={(event) => setTenantName(event.target.value)}
                      placeholder="Northstar Performance"
                      required
                    />
                  </label>
                  <button className="btn btn-primary" disabled={isSubmitting || tenantName.trim().length < 2} type="submit">
                    {isSubmitting ? "Creating..." : "Create tenant"}
                  </button>
                </form>
              ) : (
                <div className="info-grid">
                  <div className="mini-stat">
                    <span className="mini-label">Accessible tenants</span>
                    <strong>{tenants.length}</strong>
                  </div>
                  <div className="mini-stat">
                    <span className="mini-label">Workspace slug</span>
                    <strong>{selectedTenant.tenant.slug}</strong>
                  </div>
                </div>
              )}
            </div>

            <div className="panel">
              <div className="panel-kicker">2. Client record</div>
              <h3>{selectedClient ? selectedClient.name : "Create a client inside the workspace"}</h3>
              <p className="muted-copy">
                Client records scope connected accounts, audits, and the workspace memory handoff.
              </p>

              {!selectedClient ? (
                <form className="form-grid" onSubmit={submitClient}>
                  <label className="span-2">
                    <span>Client name</span>
                    <input
                      value={clientName}
                      onChange={(event) => setClientName(event.target.value)}
                      placeholder="ACME Growth"
                      required
                    />
                  </label>
                  <label>
                    <span>Industry</span>
                    <input
                      value={industry}
                      onChange={(event) => setIndustry(event.target.value)}
                      placeholder="SaaS"
                    />
                  </label>
                  <label>
                    <span>Business type</span>
                    <input
                      value={businessType}
                      onChange={(event) => setBusinessType(event.target.value)}
                      placeholder="Agency client"
                    />
                  </label>
                  <div className="span-2">
                    <button
                      className="btn btn-secondary"
                      disabled={!selectedTenant || isSubmitting || clientName.trim().length < 2}
                      type="submit"
                    >
                      {isSubmitting ? "Creating..." : "Create client"}
                    </button>
                  </div>
                </form>
              ) : (
                <div className="info-grid">
                  <div className="mini-stat">
                    <span className="mini-label">Client key</span>
                    <strong>{selectedClient.client_key}</strong>
                  </div>
                  <div className="mini-stat">
                    <span className="mini-label">Industry</span>
                    <strong>{selectedClient.industry || "Unspecified"}</strong>
                  </div>
                </div>
              )}
            </div>

            {(formError || error) ? <div className="alert-banner danger">{formError || error}</div> : null}
          </div>
        </section>

        <section className="onboarding-actions">
          <div className="section-heading">
            <div>
              <div className="panel-kicker">3. Connect channels</div>
              <h2>OAuth handoff is now tenant and client aware</h2>
              <p className="muted-copy">The buttons below call the same backend routes we just smoke tested from the terminal.</p>
            </div>
          </div>

          <div className="tile-grid">
            {[
              { key: "google_ads", label: "Google Ads", copy: "Search, Display, Video, and Performance Max.", provider: "google" as const, icon: "ads_click" },
              { key: "meta_ads", label: "Meta Ads", copy: "Facebook and Instagram placements.", provider: "meta" as const, icon: "hub" },
              { key: "linkedin_ads", label: "LinkedIn Ads", copy: "Planned next provider bridge.", provider: null, icon: "business_center" },
              { key: "tiktok_ads", label: "TikTok Ads", copy: "Planned next provider bridge.", provider: null, icon: "music_video" },
            ].map((item) => {
              const isConnected = accountStatus.has(item.key);
              const disabled = !selectedTenant || !selectedClient || !item.provider;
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
                    <span className="connect-state">
                      {isConnected ? accountStatus.get(item.key) : disabled ? "Create workspace + client first" : "Ready to connect"}
                    </span>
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
                      {isConnected ? "Reconnect" : item.provider ? "Connect" : "Soon"}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>

          <div className="panel muted">
            <div className="panel-kicker">4. Launch condition</div>
            <h3>Move to Control Tower when at least one channel is active</h3>
            <p className="muted-copy">
              Google callback will redirect back into the frontend and refresh the connected accounts table for the selected client.
            </p>
            <Link className="btn btn-primary" to={selectedTenant && selectedClient ? "/channels" : "/onboarding"}>
              Review channel status
            </Link>
          </div>
        </section>
      </div>
    </div>
  );
};
