import { config } from "./config";

export type TenantSummary = {
  id: string;
  slug: string;
  name: string;
  status: string;
  created_at: string;
  updated_at: string;
};

export type TenantMembership = {
  tenant: TenantSummary;
  role: string;
  status: string;
  is_default: boolean;
};

export type TenantListResponse = {
  tenants: TenantMembership[];
};

export type ClientRecord = {
  id: string;
  tenant_id: string;
  client_key: string;
  name: string;
  industry: string | null;
  business_type: string | null;
  lifecycle_stage: string | null;
  active_platforms: string[];
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type ClientListResponse = {
  clients: ClientRecord[];
};

export type ConnectedAccount = {
  id: string;
  tenant_id: string;
  client_id: string;
  platform: string;
  status: string;
  platform_account_id: string;
  platform_account_name: string | null;
  connection_label: string | null;
  login_customer_id: string | null;
  scopes: string[];
  token_expires_at: string | null;
  last_refreshed_at: string | null;
  disconnected_at: string | null;
  last_error: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type ConnectedAccountListResponse = {
  accounts: ConnectedAccount[];
};

export type OAuthInitiateResponse = {
  authorization_url: string;
  state: string;
  provider: "google" | "meta";
  tenant_id: string;
  client_id: string;
};

export type AuditRunResponse = {
  audit_run_id: string;
  tenant_id: string;
  client_id: string;
  command: string;
  status: string;
  artifacts_uri: string | null;
  workspace_uri: string | null;
  aggregate_health_score: number | null;
  summary: string | null;
  output_files: { name: string; path: string }[];
};

type RequestOptions = {
  method?: "GET" | "POST" | "DELETE";
  accessToken: string;
  body?: unknown;
};

export const apiRequest = async <T>(path: string, options: RequestOptions): Promise<T> => {
  const response = await fetch(`${config.apiBaseUrl}${path}`, {
    method: options.method ?? "GET",
    headers: {
      Authorization: `Bearer ${options.accessToken}`,
      "Content-Type": "application/json",
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed for ${path}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
};
