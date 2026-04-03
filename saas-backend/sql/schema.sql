CREATE TYPE tenant_status AS ENUM ('active', 'inactive');
CREATE TYPE audit_run_status AS ENUM ('queued', 'running', 'completed', 'failed');
CREATE TYPE audit_command AS ENUM (
  'audit',
  'plan',
  'google',
  'meta',
  'linkedin',
  'tiktok',
  'microsoft',
  'youtube',
  'landing',
  'budget',
  'creative',
  'competitor'
);

CREATE TABLE tenants (
  id UUID PRIMARY KEY REFERENCES auth.users (id) ON DELETE CASCADE,
  slug VARCHAR(100) NOT NULL UNIQUE,
  name VARCHAR(255) NOT NULL,
  status tenant_status NOT NULL DEFAULT 'active',
  settings JSONB NOT NULL DEFAULT '{}'::JSONB,
  workspace_root VARCHAR(512),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE clients (
  id UUID PRIMARY KEY,
  tenant_id UUID NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
  client_key VARCHAR(100) NOT NULL,
  name VARCHAR(255) NOT NULL,
  industry VARCHAR(120),
  business_type VARCHAR(120),
  lifecycle_stage VARCHAR(120),
  active_platforms TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
  metadata JSONB NOT NULL DEFAULT '{}'::JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_clients_tenant_client_key UNIQUE (tenant_id, client_key)
);

CREATE TABLE audit_runs (
  id UUID PRIMARY KEY,
  tenant_id UUID NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
  client_id UUID NOT NULL REFERENCES clients (id) ON DELETE CASCADE,
  command audit_command NOT NULL,
  business_type VARCHAR(120),
  requested_platforms TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
  status audit_run_status NOT NULL DEFAULT 'queued',
  input_payload JSONB NOT NULL DEFAULT '{}'::JSONB,
  result_summary JSONB NOT NULL DEFAULT '{}'::JSONB,
  output_manifest JSONB NOT NULL DEFAULT '{}'::JSONB,
  artifacts_uri VARCHAR(1024),
  workspace_uri VARCHAR(1024),
  aggregate_score NUMERIC(5, 2),
  failure_reason TEXT,
  started_at TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_clients_tenant_id ON clients (tenant_id);
CREATE INDEX ix_audit_runs_tenant_id ON audit_runs (tenant_id);
CREATE INDEX ix_audit_runs_client_id ON audit_runs (client_id);

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE clients ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_runs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tenants_select_own ON tenants;
CREATE POLICY tenants_select_own
ON tenants
FOR SELECT
TO authenticated
USING ((SELECT auth.uid()) IS NOT NULL AND id = (SELECT auth.uid()));

DROP POLICY IF EXISTS tenants_insert_own ON tenants;
CREATE POLICY tenants_insert_own
ON tenants
FOR INSERT
TO authenticated
WITH CHECK ((SELECT auth.uid()) IS NOT NULL AND id = (SELECT auth.uid()));

DROP POLICY IF EXISTS tenants_update_own ON tenants;
CREATE POLICY tenants_update_own
ON tenants
FOR UPDATE
TO authenticated
USING ((SELECT auth.uid()) IS NOT NULL AND id = (SELECT auth.uid()))
WITH CHECK ((SELECT auth.uid()) IS NOT NULL AND id = (SELECT auth.uid()));

DROP POLICY IF EXISTS tenants_delete_own ON tenants;
CREATE POLICY tenants_delete_own
ON tenants
FOR DELETE
TO authenticated
USING ((SELECT auth.uid()) IS NOT NULL AND id = (SELECT auth.uid()));

DROP POLICY IF EXISTS clients_select_own_tenant ON clients;
CREATE POLICY clients_select_own_tenant
ON clients
FOR SELECT
TO authenticated
USING ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS clients_insert_own_tenant ON clients;
CREATE POLICY clients_insert_own_tenant
ON clients
FOR INSERT
TO authenticated
WITH CHECK ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS clients_update_own_tenant ON clients;
CREATE POLICY clients_update_own_tenant
ON clients
FOR UPDATE
TO authenticated
USING ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()))
WITH CHECK ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS clients_delete_own_tenant ON clients;
CREATE POLICY clients_delete_own_tenant
ON clients
FOR DELETE
TO authenticated
USING ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS audit_runs_select_own_tenant ON audit_runs;
CREATE POLICY audit_runs_select_own_tenant
ON audit_runs
FOR SELECT
TO authenticated
USING ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS audit_runs_insert_own_tenant ON audit_runs;
CREATE POLICY audit_runs_insert_own_tenant
ON audit_runs
FOR INSERT
TO authenticated
WITH CHECK ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS audit_runs_update_own_tenant ON audit_runs;
CREATE POLICY audit_runs_update_own_tenant
ON audit_runs
FOR UPDATE
TO authenticated
USING ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()))
WITH CHECK ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS audit_runs_delete_own_tenant ON audit_runs;
CREATE POLICY audit_runs_delete_own_tenant
ON audit_runs
FOR DELETE
TO authenticated
USING ((SELECT auth.uid()) IS NOT NULL AND tenant_id = (SELECT auth.uid()));

INSERT INTO storage.buckets (id, name, public, allowed_mime_types, file_size_limit)
VALUES (
  'copilot-workspaces',
  'copilot-workspaces',
  FALSE,
  ARRAY['text/markdown', 'text/plain'],
  1048576
)
ON CONFLICT (id) DO UPDATE
SET public = EXCLUDED.public;

DROP POLICY IF EXISTS workspace_objects_select_own_tenant ON storage.objects;
CREATE POLICY workspace_objects_select_own_tenant
ON storage.objects
FOR SELECT
TO authenticated
USING (
  bucket_id = 'copilot-workspaces'
  AND (storage.foldername(name))[1] = ((SELECT auth.uid())::text)
);

DROP POLICY IF EXISTS workspace_objects_insert_own_tenant ON storage.objects;
CREATE POLICY workspace_objects_insert_own_tenant
ON storage.objects
FOR INSERT
TO authenticated
WITH CHECK (
  bucket_id = 'copilot-workspaces'
  AND (storage.foldername(name))[1] = ((SELECT auth.uid())::text)
);

DROP POLICY IF EXISTS workspace_objects_update_own_tenant ON storage.objects;
CREATE POLICY workspace_objects_update_own_tenant
ON storage.objects
FOR UPDATE
TO authenticated
USING (
  bucket_id = 'copilot-workspaces'
  AND (storage.foldername(name))[1] = ((SELECT auth.uid())::text)
)
WITH CHECK (
  bucket_id = 'copilot-workspaces'
  AND (storage.foldername(name))[1] = ((SELECT auth.uid())::text)
);

DROP POLICY IF EXISTS workspace_objects_delete_own_tenant ON storage.objects;
CREATE POLICY workspace_objects_delete_own_tenant
ON storage.objects
FOR DELETE
TO authenticated
USING (
  bucket_id = 'copilot-workspaces'
  AND (storage.foldername(name))[1] = ((SELECT auth.uid())::text)
);
