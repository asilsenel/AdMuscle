CREATE EXTENSION IF NOT EXISTS pgcrypto;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'tenant_status') THEN
    CREATE TYPE tenant_status AS ENUM ('active', 'inactive');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'tenant_membership_role') THEN
    CREATE TYPE tenant_membership_role AS ENUM ('owner', 'admin', 'manager', 'analyst', 'viewer');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'tenant_membership_status') THEN
    CREATE TYPE tenant_membership_status AS ENUM ('active', 'invited', 'revoked');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'audit_run_status') THEN
    CREATE TYPE audit_run_status AS ENUM ('queued', 'running', 'completed', 'failed');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'audit_command') THEN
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
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'connected_account_platform') THEN
    CREATE TYPE connected_account_platform AS ENUM ('google_ads', 'meta_ads');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'connected_account_status') THEN
    CREATE TYPE connected_account_status AS ENUM ('active', 'disconnected', 'reauth_required', 'error');
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS tenants (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  slug VARCHAR(100) NOT NULL UNIQUE,
  name VARCHAR(255) NOT NULL,
  status tenant_status NOT NULL DEFAULT 'active',
  created_by UUID NOT NULL REFERENCES auth.users (id) ON DELETE RESTRICT,
  settings JSONB NOT NULL DEFAULT '{}'::JSONB,
  workspace_root VARCHAR(512),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tenant_memberships (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  role tenant_membership_role NOT NULL DEFAULT 'owner',
  status tenant_membership_status NOT NULL DEFAULT 'active',
  is_default BOOLEAN NOT NULL DEFAULT FALSE,
  invited_by UUID REFERENCES auth.users (id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_tenant_memberships_tenant_user UNIQUE (tenant_id, user_id)
);

CREATE TABLE IF NOT EXISTS clients (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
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

CREATE TABLE IF NOT EXISTS connected_accounts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
  client_id UUID NOT NULL REFERENCES clients (id) ON DELETE CASCADE,
  platform connected_account_platform NOT NULL,
  status connected_account_status NOT NULL DEFAULT 'active',
  platform_account_id VARCHAR(255) NOT NULL,
  platform_account_name VARCHAR(255),
  connection_label VARCHAR(255),
  login_customer_id VARCHAR(64),
  scopes TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
  access_token_encrypted TEXT,
  refresh_token_encrypted TEXT,
  token_expires_at TIMESTAMPTZ,
  last_refreshed_at TIMESTAMPTZ,
  connected_by UUID NOT NULL REFERENCES auth.users (id) ON DELETE RESTRICT,
  disconnected_at TIMESTAMPTZ,
  last_error TEXT,
  metadata JSONB NOT NULL DEFAULT '{}'::JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_connected_accounts_client_platform_account UNIQUE (client_id, platform, platform_account_id)
);

CREATE TABLE IF NOT EXISTS oauth_connection_states (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
  client_id UUID NOT NULL REFERENCES clients (id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES auth.users (id) ON DELETE CASCADE,
  platform connected_account_platform NOT NULL,
  redirect_uri VARCHAR(1024),
  expires_at TIMESTAMPTZ NOT NULL,
  consumed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_runs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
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

ALTER TABLE IF EXISTS public.tenants
  DROP CONSTRAINT IF EXISTS tenants_id_fkey;

ALTER TABLE IF EXISTS public.tenants
  ADD COLUMN IF NOT EXISTS created_by UUID;

UPDATE public.tenants t
SET created_by = t.id
WHERE t.created_by IS NULL
  AND EXISTS (
    SELECT 1
    FROM auth.users u
    WHERE u.id = t.id
  );

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'tenants_created_by_fkey'
      AND conrelid = 'public.tenants'::regclass
  ) THEN
    ALTER TABLE public.tenants
      ADD CONSTRAINT tenants_created_by_fkey
      FOREIGN KEY (created_by) REFERENCES auth.users (id) ON DELETE RESTRICT;
  END IF;
END $$;

INSERT INTO public.tenant_memberships (
  tenant_id,
  user_id,
  role,
  status,
  is_default,
  invited_by
)
SELECT
  t.id,
  t.created_by,
  'owner'::tenant_membership_role,
  'active'::tenant_membership_status,
  TRUE,
  t.created_by
FROM public.tenants t
WHERE t.created_by IS NOT NULL
ON CONFLICT (tenant_id, user_id) DO NOTHING;

CREATE INDEX IF NOT EXISTS ix_tenants_created_by ON tenants (created_by);
CREATE INDEX IF NOT EXISTS ix_tenant_memberships_tenant_id ON tenant_memberships (tenant_id);
CREATE INDEX IF NOT EXISTS ix_tenant_memberships_user_id ON tenant_memberships (user_id);
CREATE INDEX IF NOT EXISTS ix_clients_tenant_id ON clients (tenant_id);
CREATE INDEX IF NOT EXISTS ix_connected_accounts_tenant_id ON connected_accounts (tenant_id);
CREATE INDEX IF NOT EXISTS ix_connected_accounts_client_id ON connected_accounts (client_id);
CREATE INDEX IF NOT EXISTS ix_oauth_connection_states_tenant_id ON oauth_connection_states (tenant_id);
CREATE INDEX IF NOT EXISTS ix_oauth_connection_states_client_id ON oauth_connection_states (client_id);
CREATE INDEX IF NOT EXISTS ix_oauth_connection_states_user_id ON oauth_connection_states (user_id);
CREATE INDEX IF NOT EXISTS ix_audit_runs_tenant_id ON audit_runs (tenant_id);
CREATE INDEX IF NOT EXISTS ix_audit_runs_client_id ON audit_runs (client_id);

CREATE OR REPLACE FUNCTION public.is_tenant_member(target_tenant UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id = target_tenant
      AND tm.user_id = auth.uid()
      AND tm.status = 'active'
  );
$$;

CREATE OR REPLACE FUNCTION public.has_tenant_role(target_tenant UUID, allowed_roles TEXT[])
RETURNS BOOLEAN
LANGUAGE sql
STABLE
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id = target_tenant
      AND tm.user_id = auth.uid()
      AND tm.status = 'active'
      AND tm.role::TEXT = ANY (allowed_roles)
  );
$$;

CREATE OR REPLACE FUNCTION public.is_tenant_creator(target_tenant UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.tenants t
    WHERE t.id = target_tenant
      AND t.created_by = auth.uid()
  );
$$;

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE clients ENABLE ROW LEVEL SECURITY;
ALTER TABLE connected_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE oauth_connection_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_runs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tenants_select_member ON tenants;
CREATE POLICY tenants_select_member
ON tenants
FOR SELECT
TO authenticated
USING (public.is_tenant_member(id));

DROP POLICY IF EXISTS tenants_insert_creator ON tenants;
CREATE POLICY tenants_insert_creator
ON tenants
FOR INSERT
TO authenticated
WITH CHECK (created_by = auth.uid());

DROP POLICY IF EXISTS tenants_update_admin ON tenants;
CREATE POLICY tenants_update_admin
ON tenants
FOR UPDATE
TO authenticated
USING (public.has_tenant_role(id, ARRAY['owner', 'admin']))
WITH CHECK (public.has_tenant_role(id, ARRAY['owner', 'admin']));

DROP POLICY IF EXISTS tenants_delete_owner ON tenants;
CREATE POLICY tenants_delete_owner
ON tenants
FOR DELETE
TO authenticated
USING (public.has_tenant_role(id, ARRAY['owner']));

DROP POLICY IF EXISTS tenant_memberships_select_self_or_admin ON tenant_memberships;
CREATE POLICY tenant_memberships_select_self_or_admin
ON tenant_memberships
FOR SELECT
TO authenticated
USING (
  user_id = auth.uid()
  OR public.has_tenant_role(tenant_id, ARRAY['owner', 'admin'])
);

DROP POLICY IF EXISTS tenant_memberships_insert_owner_or_admin ON tenant_memberships;
CREATE POLICY tenant_memberships_insert_owner_or_admin
ON tenant_memberships
FOR INSERT
TO authenticated
WITH CHECK (
  (
    user_id = auth.uid()
    AND role = 'owner'
    AND status = 'active'
    AND public.is_tenant_creator(tenant_id)
  )
  OR public.has_tenant_role(tenant_id, ARRAY['owner', 'admin'])
);

DROP POLICY IF EXISTS tenant_memberships_update_owner_or_admin ON tenant_memberships;
CREATE POLICY tenant_memberships_update_owner_or_admin
ON tenant_memberships
FOR UPDATE
TO authenticated
USING (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin']))
WITH CHECK (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin']));

DROP POLICY IF EXISTS tenant_memberships_delete_owner ON tenant_memberships;
CREATE POLICY tenant_memberships_delete_owner
ON tenant_memberships
FOR DELETE
TO authenticated
USING (public.has_tenant_role(tenant_id, ARRAY['owner']));

DROP POLICY IF EXISTS clients_select_member ON clients;
CREATE POLICY clients_select_member
ON clients
FOR SELECT
TO authenticated
USING (public.is_tenant_member(tenant_id));

DROP POLICY IF EXISTS clients_insert_writer ON clients;
CREATE POLICY clients_insert_writer
ON clients
FOR INSERT
TO authenticated
WITH CHECK (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager']));

DROP POLICY IF EXISTS clients_update_writer ON clients;
CREATE POLICY clients_update_writer
ON clients
FOR UPDATE
TO authenticated
USING (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager']))
WITH CHECK (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager']));

DROP POLICY IF EXISTS clients_delete_writer ON clients;
CREATE POLICY clients_delete_writer
ON clients
FOR DELETE
TO authenticated
USING (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager']));

DROP POLICY IF EXISTS connected_accounts_select_member ON connected_accounts;
CREATE POLICY connected_accounts_select_member
ON connected_accounts
FOR SELECT
TO authenticated
USING (public.is_tenant_member(tenant_id));

DROP POLICY IF EXISTS connected_accounts_insert_writer ON connected_accounts;
CREATE POLICY connected_accounts_insert_writer
ON connected_accounts
FOR INSERT
TO authenticated
WITH CHECK (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager']));

DROP POLICY IF EXISTS connected_accounts_update_writer ON connected_accounts;
CREATE POLICY connected_accounts_update_writer
ON connected_accounts
FOR UPDATE
TO authenticated
USING (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager']))
WITH CHECK (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager']));

DROP POLICY IF EXISTS connected_accounts_delete_writer ON connected_accounts;
CREATE POLICY connected_accounts_delete_writer
ON connected_accounts
FOR DELETE
TO authenticated
USING (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager']));

DROP POLICY IF EXISTS oauth_states_select_self_or_admin ON oauth_connection_states;
CREATE POLICY oauth_states_select_self_or_admin
ON oauth_connection_states
FOR SELECT
TO authenticated
USING (
  user_id = auth.uid()
  OR public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager'])
);

DROP POLICY IF EXISTS oauth_states_insert_writer ON oauth_connection_states;
CREATE POLICY oauth_states_insert_writer
ON oauth_connection_states
FOR INSERT
TO authenticated
WITH CHECK (
  user_id = auth.uid()
  AND public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager'])
);

DROP POLICY IF EXISTS oauth_states_update_self_or_admin ON oauth_connection_states;
CREATE POLICY oauth_states_update_self_or_admin
ON oauth_connection_states
FOR UPDATE
TO authenticated
USING (
  user_id = auth.uid()
  OR public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager'])
)
WITH CHECK (
  user_id = auth.uid()
  OR public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager'])
);

DROP POLICY IF EXISTS oauth_states_delete_self_or_admin ON oauth_connection_states;
CREATE POLICY oauth_states_delete_self_or_admin
ON oauth_connection_states
FOR DELETE
TO authenticated
USING (
  user_id = auth.uid()
  OR public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager'])
);

DROP POLICY IF EXISTS audit_runs_select_member ON audit_runs;
CREATE POLICY audit_runs_select_member
ON audit_runs
FOR SELECT
TO authenticated
USING (public.is_tenant_member(tenant_id));

DROP POLICY IF EXISTS audit_runs_insert_operator ON audit_runs;
CREATE POLICY audit_runs_insert_operator
ON audit_runs
FOR INSERT
TO authenticated
WITH CHECK (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager', 'analyst']));

DROP POLICY IF EXISTS audit_runs_update_operator ON audit_runs;
CREATE POLICY audit_runs_update_operator
ON audit_runs
FOR UPDATE
TO authenticated
USING (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager', 'analyst']))
WITH CHECK (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin', 'manager', 'analyst']));

DROP POLICY IF EXISTS audit_runs_delete_admin ON audit_runs;
CREATE POLICY audit_runs_delete_admin
ON audit_runs
FOR DELETE
TO authenticated
USING (public.has_tenant_role(tenant_id, ARRAY['owner', 'admin']));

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

DROP POLICY IF EXISTS workspace_objects_select_member ON storage.objects;
CREATE POLICY workspace_objects_select_member
ON storage.objects
FOR SELECT
TO authenticated
USING (
  bucket_id = 'copilot-workspaces'
  AND EXISTS (
    SELECT 1
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id::TEXT = (storage.foldername(name))[1]
      AND tm.user_id = auth.uid()
      AND tm.status = 'active'
  )
);

DROP POLICY IF EXISTS workspace_objects_insert_writer ON storage.objects;
CREATE POLICY workspace_objects_insert_writer
ON storage.objects
FOR INSERT
TO authenticated
WITH CHECK (
  bucket_id = 'copilot-workspaces'
  AND EXISTS (
    SELECT 1
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id::TEXT = (storage.foldername(name))[1]
      AND tm.user_id = auth.uid()
      AND tm.status = 'active'
      AND tm.role::TEXT = ANY (ARRAY['owner', 'admin', 'manager', 'analyst'])
  )
);

DROP POLICY IF EXISTS workspace_objects_update_writer ON storage.objects;
CREATE POLICY workspace_objects_update_writer
ON storage.objects
FOR UPDATE
TO authenticated
USING (
  bucket_id = 'copilot-workspaces'
  AND EXISTS (
    SELECT 1
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id::TEXT = (storage.foldername(name))[1]
      AND tm.user_id = auth.uid()
      AND tm.status = 'active'
      AND tm.role::TEXT = ANY (ARRAY['owner', 'admin', 'manager', 'analyst'])
  )
)
WITH CHECK (
  bucket_id = 'copilot-workspaces'
  AND EXISTS (
    SELECT 1
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id::TEXT = (storage.foldername(name))[1]
      AND tm.user_id = auth.uid()
      AND tm.status = 'active'
      AND tm.role::TEXT = ANY (ARRAY['owner', 'admin', 'manager', 'analyst'])
  )
);

DROP POLICY IF EXISTS workspace_objects_delete_writer ON storage.objects;
CREATE POLICY workspace_objects_delete_writer
ON storage.objects
FOR DELETE
TO authenticated
USING (
  bucket_id = 'copilot-workspaces'
  AND EXISTS (
    SELECT 1
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id::TEXT = (storage.foldername(name))[1]
      AND tm.user_id = auth.uid()
      AND tm.status = 'active'
      AND tm.role::TEXT = ANY (ARRAY['owner', 'admin', 'manager'])
  )
);
