import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { useWorkspace } from "../contexts/WorkspaceContext";

export const GoogleCallbackPage = () => {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const {
    refreshWorkspace,
    setSelectedClientId,
    setSelectedTenantId,
  } = useWorkspace();
  const [message, setMessage] = useState("Finalizing the Google connection...");

  useEffect(() => {
    const success = params.get("success");
    const tenantId = params.get("tenant_id");
    const clientId = params.get("client_id");
    const error = params.get("error") || params.get("error_description");

    if (error) {
      setMessage(error);
      return;
    }

    if (tenantId) {
      setSelectedTenantId(tenantId);
    }
    if (clientId) {
      setSelectedClientId(clientId);
    }

    if (success === "true") {
      void refreshWorkspace().finally(() => {
        setMessage("Google Ads account connected successfully. Redirecting to channels...");
        window.setTimeout(() => navigate("/channels", { replace: true }), 1800);
      });
    }
  }, [navigate, params, refreshWorkspace, setSelectedClientId, setSelectedTenantId]);

  const isSuccess = params.get("success") === "true" && !params.get("error");

  return (
    <div className="callback-shell">
      <div className="glass-card callback-card">
        <div className={`status-led large${isSuccess ? " is-live" : ""}`} />
        <div className="panel-kicker">OAuth callback</div>
        <h2>{isSuccess ? "Google connection received" : "Google callback returned with an issue"}</h2>
        <p className="muted-copy">{message}</p>
        <div className="action-row">
          <Link className="btn btn-primary" to="/channels">
            Go to channels
          </Link>
          <Link className="btn btn-secondary" to="/overview">
            Open control tower
          </Link>
        </div>
      </div>
    </div>
  );
};
