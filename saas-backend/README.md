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
- `Tenant`, `Client`, and `AuditRun` SQLAlchemy models
- Supabase-authenticated dependency wiring with JWT claim propagation into SQLAlchemy
- `ClaudeAdsRunner` to stage inputs, invoke Claude Code, and capture artifacts
- `WorkspaceManager` to translate Claude Ads outputs into Copilot
  `workspace/ads/*.md` memory files and upload them into Supabase Storage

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
- uses the authenticated session to upsert the tenant row and create or reuse a client row
- posts a simulated Google audit request to `http://localhost:8000/api/v1/audits/run`
- prints the API JSON response
- lists `copilot-workspaces/{tenant_id}/{client_id}/workspace/ads/` and checks for
  `account.md` and `intent-map.md`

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
