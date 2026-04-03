# Phase 1 Architecture

## Why FastAPI

`claude-ads-main` already leans on Python tooling for optional scripts, so the
backend stays in Python to reduce operational split-brain during Phase 1.

## Boundaries

- `claude-ads-main` remains an external execution dependency.
- `google-ads-copilot-main` remains an external workspace contract.
- `saas-backend` owns tenancy, persistence, orchestration, and artifact storage.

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

1. API validates `tenant_id` and `client_id`.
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
  `authenticated` database role so `auth.uid()`-based RLS policies can apply to
  ORM queries too.
