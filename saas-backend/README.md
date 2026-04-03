# Omni-Channel SaaS Backend

Phase 1 backend wrapper around `claude-ads-main`, designed to seed the Phase 2
`google-ads-copilot-main` workspace model without coupling the two repos
internally.

## Stack

- FastAPI
- SQLAlchemy 2.0
- Supabase Postgres via `psycopg`
- Supabase Storage for Copilot workspace persistence

## What exists

- `POST /api/v1/audits/run` to create and execute a tenant-scoped audit run
- user-to-tenant memberships via `tenant_memberships`
- `Tenant`, `Client`, `ConnectedAccount`, `OAuthConnectionState`, and `AuditRun` models
- Supabase-authenticated dependency wiring with JWT claim propagation into SQLAlchemy
- `ClaudeAdsRunner` to stage inputs, invoke Claude Code, and capture artifacts
- `WorkspaceManager` to translate Claude Ads outputs into Copilot
  `workspace/ads/*.md` memory files and upload them into Supabase Storage
- tenant-aware Google/Meta OAuth initiation, callback, refresh, and disconnect endpoints

## Multi-tenant model

- `auth.users` remains the user identity source
- `tenants` represent agencies or workspaces
- `tenant_memberships` maps users to one or more tenants with roles
- `clients` belong to tenants
- `connected_accounts` belong to both tenant and client scopes

This replaces the earlier `tenant_id == auth.uid()` shortcut. A single user can
now see and work across multiple tenants.

## Runtime modes

- `simulate`: creates deterministic placeholder outputs for local development
- `installed`: requires Claude Ads already installed into `~/.claude/skills`
- `repo_sync`: copies the bundled `claude-ads-main` repo into the Claude runtime
  directories before invoking the CLI

## Required environment

- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`
- `SUPABASE_JWT_SECRET`
- `SUPABASE_WORKSPACE_BUCKET`
- `TOKEN_ENCRYPTION_KEY`
- `OAUTH_STATE_SECRET`
- `GOOGLE_ADS_CLIENT_ID`
- `GOOGLE_ADS_CLIENT_SECRET`
- `GOOGLE_ADS_DEVELOPER_TOKEN`
- `GOOGLE_ADS_REDIRECT_URI`
- `META_APP_ID`
- `META_APP_SECRET`
- `META_REDIRECT_URI`
- `DATABASE_URL`
- `TEST_EMAIL`
- `TEST_PASSWORD`

## Local run

```bash
cd /Users/asil/PycharmProjects/Omnichannel_B2B_Saas/saas-backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn app.main:app --reload
```

## End-to-end simulate test

Keep `CLAUDE_ADS_RUNTIME_MODE=simulate` in `.env` and make sure the schema in
`sql/schema.sql` has already been applied in Supabase.

Terminal 1:

```bash
cd /Users/asil/PycharmProjects/Omnichannel_B2B_Saas/saas-backend
source .venv/bin/activate
uvicorn app.main:app --reload
```

Terminal 2:

```bash
cd /Users/asil/PycharmProjects/Omnichannel_B2B_Saas/saas-backend
source .venv/bin/activate
python tests/test_e2e_simulate.py
```

If `localhost:8000` is already serving a different FastAPI app, the test script
will detect that `/api/v1/audits/run` is missing and automatically fall back to
the local `saas-backend` ASGI app in-process.

What the script does:

- signs in to Supabase with `TEST_EMAIL` and `TEST_PASSWORD`
- creates or reuses a tenant plus `tenant_memberships` owner row for the user
- creates or reuses a client row under that tenant
- posts a simulated Google audit request to `http://localhost:8000/api/v1/audits/run`
- prints the API JSON response
- lists `copilot-workspaces/{tenant_id}/{client_id}/workspace/ads/` and checks for
  `account.md` and `intent-map.md`

## Google OAuth smoke tests

These scripts stay in the backend boundary. They do not touch the frontend, but
the callback exchange test still requires a real Google consent screen in a
browser because Google OAuth cannot complete headlessly from a plain terminal
without browser authentication.

Google connect URL generation:

```bash
cd /Users/asil/PycharmProjects/Omnichannel_B2B_Saas/saas-backend
source .venv/bin/activate
python tests/test_google_connect.py
```

Real callback exchange:

```bash
cd /Users/asil/PycharmProjects/Omnichannel_B2B_Saas/saas-backend
source .venv/bin/activate
python tests/test_google_callback_exchange.py
```

What this does:

- signs in with `TEST_EMAIL` and `TEST_PASSWORD`
- resolves the tenant and smoke client
- creates a Google OAuth state and prints the authorization URL
- waits for you to complete the Google consent flow in the browser
- polls `oauth_connection_states` until the backend consumes the state
- lists tenant/client connected accounts to confirm callback completion

Connected account persistence check:

```bash
cd /Users/asil/PycharmProjects/Omnichannel_B2B_Saas/saas-backend
source .venv/bin/activate
python tests/test_connected_accounts_persistence.py
```

What this does:

- calls `GET /api/v1/tenants/{tenant_id}/clients/{client_id}/accounts`
- queries the `connected_accounts` table through the authenticated Supabase session
- cross-checks that the API-visible Google account exists in Supabase with the same ids and status

Google token refresh smoke test:

```bash
cd /Users/asil/PycharmProjects/Omnichannel_B2B_Saas/saas-backend
source .venv/bin/activate
python tests/test_google_refresh.py
```

What this does:

- loads the existing Google connected account for the smoke client
- calls `POST /api/v1/tenants/{tenant_id}/accounts/{account_id}/refresh`
- verifies that the account stays `active` and `last_refreshed_at` advances

## New backend endpoints

- `GET /api/v1/tenants`
- `POST /api/v1/tenants`
- `GET /api/v1/tenants/{tenant_id}/clients`
- `POST /api/v1/tenants/{tenant_id}/clients`
- `GET /api/v1/tenants/{tenant_id}/clients/{client_id}/accounts`
- `POST /api/v1/tenants/{tenant_id}/clients/{client_id}/accounts/google/connect`
- `POST /api/v1/tenants/{tenant_id}/clients/{client_id}/accounts/meta/connect`
- `GET /api/v1/oauth/google/callback`
- `GET /api/v1/oauth/meta/callback`
- `POST /api/v1/tenants/{tenant_id}/accounts/{account_id}/refresh`
- `DELETE /api/v1/tenants/{tenant_id}/accounts/{account_id}`

## Migration note

`sql/schema.sql` is now a Phase 1.75 target schema, not a small diff from the
earlier single-user-per-tenant design. If your Supabase project already has the
old schema applied, treat this as a migration step and update the database
carefully instead of assuming it is a no-op.

## Project layout

```text
saas-backend/
├── app/
│   ├── api/v1/routes/
│   ├── core/
│   ├── db/
│   ├── models/
│   ├── schemas/
│   └── services/
├── docs/
├── sql/
└── tests/
```
