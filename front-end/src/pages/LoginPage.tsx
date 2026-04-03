import { FormEvent, useState } from "react";
import { Navigate } from "react-router-dom";

import { useAuth } from "../contexts/AuthContext";

export const LoginPage = () => {
  const { error, loading, session, signIn } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  if (!loading && session) {
    return <Navigate to="/" replace />;
  }

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setLocalError(null);
    setIsSubmitting(true);
    try {
      await signIn(email, password);
    } catch (signInError) {
      setLocalError(signInError instanceof Error ? signInError.message : "Sign-in failed.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="auth-shell">
      <section className="auth-hero">
        <div className="eyebrow">Operational Architect</div>
        <h1>AdMuscle turns disconnected ad channels into a single operating system.</h1>
        <p>
          Diagnose accounts, create strategy memory, and hand execution-ready workspaces into the next
          stage without leaving the same tenant boundary.
        </p>
        <div className="feature-stack">
          <div className="feature-card">
            <span className="material-symbols-outlined">ads_click</span>
            <div>
              <strong>Tenant-scoped onboarding</strong>
              <span>Map users to multiple agency workspaces and client portfolios.</span>
            </div>
          </div>
          <div className="feature-card">
            <span className="material-symbols-outlined">hub</span>
            <div>
              <strong>Google connect bridge</strong>
              <span>Trigger OAuth from the frontend and land connected accounts back into the selected client.</span>
            </div>
          </div>
          <div className="feature-card">
            <span className="material-symbols-outlined">neurology</span>
            <div>
              <strong>Simulated audit loop</strong>
              <span>Run Claude-backed audits now and preserve workspace memory for the operator phase.</span>
            </div>
          </div>
        </div>
      </section>

      <section className="auth-panel">
        <div className="glass-card">
          <div className="panel-kicker">Sign in</div>
          <h2>Access your Media OS workspace</h2>
          <p className="muted-copy">Use a Supabase-authenticated agency user. The backend will scope tenants via memberships.</p>

          <form className="form-stack" onSubmit={onSubmit}>
            <label>
              <span>Email</span>
              <input
                autoComplete="email"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="agency@admuscle.io"
                required
              />
            </label>

            <label>
              <span>Password</span>
              <input
                autoComplete="current-password"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="••••••••"
                required
              />
            </label>

            {(localError || error) ? <div className="alert-banner danger">{localError || error}</div> : null}

            <button className="btn btn-primary btn-large" disabled={isSubmitting} type="submit">
              {isSubmitting ? "Signing in..." : "Enter workspace"}
            </button>
          </form>
        </div>
      </section>
    </div>
  );
};
