# Phase 1 Architecture

## Why FastAPI

`claude-ads-main` already leans on Python tooling for optional scripts, so the
backend stays in Python to reduce operational split-brain during Phase 1.

## Boundaries

- `claude-ads-main` remains an external execution dependency.
- `google-ads-copilot-main` remains an external workspace contract.
- `saas-backend` owns tenancy, persistence, orchestration, and artifact storage.

## Tenant and user model

- Users live in Supabase `auth.users`.
- Tenants are first-class agency workspaces.
- `tenant_memberships` maps many users to many tenants with owner/admin/manager/analyst/viewer roles.
- Clients belong to tenants.
- Connected ad accounts belong to tenant + client scope, not directly to a user.

This is the Phase 1.75 change that makes "one user can see multiple tenants"
possible without reusing `auth.uid()` as the tenant primary key.

## Claude Ads mechanics captured here

- Routing lives in `claude-ads-main/ads/SKILL.md`.
- `/ads audit` fans out into parallel subagents and expects markdown
  deliverables plus internal JSON score validation.
- RAG is on-demand via `~/.claude/skills/ads/references/*.md`; the backend
  should not preload that corpus itself.

## Handoff mechanics captured here

- Google Ads Copilot compounds memory in `workspace/ads/*.md`.
- The backend seeds that memory after Phase 1 audits so Phase 2 starts from
  account goals, findings, and early intent hypotheses instead of a blank
  workspace.
- Workspace storage is tenant-isolated in Supabase Storage at:
  `supabase://copilot-workspaces/{tenant_id}/{client_id}/workspace/ads/`

## Execution flow

1. API validates the bearer token and resolves tenant membership.
2. `AuditRun` is persisted with redacted request payload.
3. `ClaudeAdsRunner` writes run-scoped inputs under `var/artifacts/...`.
4. The runner either simulates, uses installed Claude Ads skills, or syncs the
   bundled repo into `~/.claude/`.
5. Claude output markdown is captured under the audit run artifact directory.
6. `WorkspaceManager` translates selected outputs into Copilot memory files and
   uploads them to Supabase Storage.
7. `AuditRun` stores artifact URI, workspace URI, result summary, and score.

## Supabase auth notes

- The FastAPI layer verifies the bearer token with Supabase Auth before any
  audit run starts.
- Each SQLAlchemy transaction sets the request JWT claims and switches to the
  `authenticated` database role so membership-based RLS policies can apply to
  ORM queries too.

## Account connection flow

1. Frontend lists accessible tenants via `GET /api/v1/tenants`.
2. Frontend creates or selects a client under the chosen tenant.
3. Frontend calls the tenant/client-scoped Google or Meta connect endpoint.
4. Backend persists an `oauth_connection_state` row and signs a short-lived state token.
5. Provider callback exchanges the auth code for tokens.
6. Tokens are encrypted at rest and saved into `connected_accounts`.
7. The connected account list becomes available per tenant/client, and tokens can be refreshed or disconnected later.
