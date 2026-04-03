import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type PropsWithChildren,
} from "react";

import { useAuth } from "./AuthContext";
import {
  apiRequest,
  type AuditRunResponse,
  type ClientListResponse,
  type ClientRecord,
  type ConnectedAccount,
  type ConnectedAccountListResponse,
  type OAuthInitiateResponse,
  type TenantListResponse,
  type TenantMembership,
} from "../lib/api";
import { config } from "../lib/config";

type WorkspaceContextValue = {
  accounts: ConnectedAccount[];
  clients: ClientRecord[];
  createClient: (payload: {
    name: string;
    clientKey?: string;
    industry?: string;
    businessType?: string;
    lifecycleStage?: string;
    activePlatforms?: string[];
  }) => Promise<ClientRecord>;
  createTenant: (payload: { name: string; slug?: string }) => Promise<TenantMembership>;
  disconnectAccount: (accountId: string) => Promise<void>;
  error: string | null;
  isBootstrapping: boolean;
  isRunningAudit: boolean;
  latestAudit: AuditRunResponse | null;
  refreshAccount: (accountId: string) => Promise<void>;
  refreshWorkspace: () => Promise<void>;
  runSimulatedAudit: () => Promise<AuditRunResponse>;
  selectedClient: ClientRecord | null;
  selectedClientId: string | null;
  selectedTenant: TenantMembership | null;
  selectedTenantId: string | null;
  setSelectedClientId: (clientId: string | null) => void;
  setSelectedTenantId: (tenantId: string | null) => void;
  startConnectFlow: (provider: "google" | "meta") => Promise<OAuthInitiateResponse>;
  tenants: TenantMembership[];
};

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

const latestAuditStorageKey = (tenantId: string, clientId: string) =>
  `admuscle.latest-audit.${tenantId}.${clientId}`;

const defaultPlatforms = (client: ClientRecord | null, accounts: ConnectedAccount[]) => {
  const names = new Set<string>(client?.active_platforms ?? []);
  for (const account of accounts) {
    if (account.status === "active") {
      names.add(account.platform.replace("_ads", ""));
    }
  }
  return [...names];
};

export const WorkspaceProvider = ({ children }: PropsWithChildren) => {
  const { accessToken, loading: authLoading, session } = useAuth();
  const [tenants, setTenants] = useState<TenantMembership[]>([]);
  const [clients, setClients] = useState<ClientRecord[]>([]);
  const [accounts, setAccounts] = useState<ConnectedAccount[]>([]);
  const [selectedTenantId, setSelectedTenantId] = useState<string | null>(null);
  const [selectedClientId, setSelectedClientId] = useState<string | null>(null);
  const [latestAudit, setLatestAudit] = useState<AuditRunResponse | null>(null);
  const [isBootstrapping, setIsBootstrapping] = useState(true);
  const [isRunningAudit, setIsRunningAudit] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const resetState = useCallback(() => {
    setTenants([]);
    setClients([]);
    setAccounts([]);
    setSelectedTenantId(null);
    setSelectedClientId(null);
    setLatestAudit(null);
    setError(null);
    setIsBootstrapping(false);
  }, []);

  const fetchTenants = useCallback(async (): Promise<TenantMembership[]> => {
    if (!accessToken) {
      return [];
    }
    const payload = await apiRequest<TenantListResponse>("/api/v1/tenants", {
      accessToken,
    });
    setTenants(payload.tenants);
    setSelectedTenantId((current) => {
      const exists = current && payload.tenants.some((item) => item.tenant.id === current);
      if (exists) {
        return current;
      }
      return payload.tenants.find((item) => item.is_default)?.tenant.id ?? payload.tenants[0]?.tenant.id ?? null;
    });
    return payload.tenants;
  }, [accessToken]);

  const fetchClients = useCallback(
    async (tenantId: string): Promise<ClientRecord[]> => {
      if (!accessToken) {
        return [];
      }
      const payload = await apiRequest<ClientListResponse>(`/api/v1/tenants/${tenantId}/clients`, {
        accessToken,
      });
      setClients(payload.clients);
      setSelectedClientId((current) => {
        const exists = current && payload.clients.some((item) => item.id === current);
        if (exists) {
          return current;
        }
        return payload.clients[0]?.id ?? null;
      });
      return payload.clients;
    },
    [accessToken],
  );

  const fetchAccounts = useCallback(
    async (tenantId: string, clientId: string): Promise<ConnectedAccount[]> => {
      if (!accessToken) {
        return [];
      }
      const payload = await apiRequest<ConnectedAccountListResponse>(
        `/api/v1/tenants/${tenantId}/clients/${clientId}/accounts`,
        { accessToken },
      );
      setAccounts(payload.accounts);
      return payload.accounts;
    },
    [accessToken],
  );

  const refreshWorkspace = useCallback(async () => {
    if (!accessToken) {
      resetState();
      return;
    }
    setError(null);
    setIsBootstrapping(true);
    try {
      const tenantRows = await fetchTenants();
      const tenantId =
        selectedTenantId && tenantRows.some((item) => item.tenant.id === selectedTenantId)
          ? selectedTenantId
          : tenantRows.find((item) => item.is_default)?.tenant.id ?? tenantRows[0]?.tenant.id ?? null;
      if (!tenantId) {
        setClients([]);
        setAccounts([]);
        setSelectedClientId(null);
        setLatestAudit(null);
        return;
      }
      const clientRows = await fetchClients(tenantId);
      const clientId =
        selectedClientId && clientRows.some((item) => item.id === selectedClientId)
          ? selectedClientId
          : clientRows[0]?.id ?? null;
      if (!clientId) {
        setAccounts([]);
        setLatestAudit(null);
        return;
      }
      await fetchAccounts(tenantId, clientId);
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : "Failed to load workspace.");
    } finally {
      setIsBootstrapping(false);
    }
  }, [
    accessToken,
    fetchAccounts,
    fetchClients,
    fetchTenants,
    resetState,
    selectedClientId,
    selectedTenantId,
  ]);

  useEffect(() => {
    if (authLoading) {
      return;
    }
    if (!session || !accessToken) {
      resetState();
      return;
    }
    void refreshWorkspace();
  }, [accessToken, authLoading, refreshWorkspace, resetState, session]);

  useEffect(() => {
    if (!selectedTenantId || !selectedClientId) {
      setLatestAudit(null);
      return;
    }
    const raw = window.localStorage.getItem(latestAuditStorageKey(selectedTenantId, selectedClientId));
    setLatestAudit(raw ? (JSON.parse(raw) as AuditRunResponse) : null);
  }, [selectedClientId, selectedTenantId]);

  useEffect(() => {
    if (!accessToken || !selectedTenantId) {
      return;
    }
    void fetchClients(selectedTenantId).catch((clientError: Error) => {
      setError(clientError.message);
    });
  }, [accessToken, fetchClients, selectedTenantId]);

  useEffect(() => {
    if (!accessToken || !selectedTenantId || !selectedClientId) {
      setAccounts([]);
      return;
    }
    void fetchAccounts(selectedTenantId, selectedClientId).catch((accountError: Error) => {
      setError(accountError.message);
    });
  }, [accessToken, fetchAccounts, selectedClientId, selectedTenantId]);

  const selectedTenant = useMemo(
    () => tenants.find((item) => item.tenant.id === selectedTenantId) ?? null,
    [selectedTenantId, tenants],
  );

  const selectedClient = useMemo(
    () => clients.find((item) => item.id === selectedClientId) ?? null,
    [clients, selectedClientId],
  );

  const createTenant = useCallback(
    async (payload: { name: string; slug?: string }) => {
      if (!accessToken) {
        throw new Error("You must be signed in to create a tenant.");
      }
      const tenantMembership = await apiRequest<TenantMembership>("/api/v1/tenants", {
        method: "POST",
        accessToken,
        body: { name: payload.name, slug: payload.slug || undefined },
      });
      setTenants((current) => [...current, tenantMembership]);
      setSelectedTenantId(tenantMembership.tenant.id);
      return tenantMembership;
    },
    [accessToken],
  );

  const createClient = useCallback(
    async (payload: {
      name: string;
      clientKey?: string;
      industry?: string;
      businessType?: string;
      lifecycleStage?: string;
      activePlatforms?: string[];
    }) => {
      if (!accessToken || !selectedTenantId) {
        throw new Error("Select a tenant before creating a client.");
      }
      const client = await apiRequest<ClientRecord>(`/api/v1/tenants/${selectedTenantId}/clients`, {
        method: "POST",
        accessToken,
        body: {
          client_key: payload.clientKey || undefined,
          name: payload.name,
          industry: payload.industry || undefined,
          business_type: payload.businessType || undefined,
          lifecycle_stage: payload.lifecycleStage || undefined,
          active_platforms: payload.activePlatforms ?? [],
          metadata: { created_from: "frontend-onboarding" },
        },
      });
      setClients((current) => [...current, client].sort((left, right) => left.name.localeCompare(right.name)));
      setSelectedClientId(client.id);
      return client;
    },
    [accessToken, selectedTenantId],
  );

  const startConnectFlow = useCallback(
    async (provider: "google" | "meta") => {
      if (!accessToken || !selectedTenantId || !selectedClientId) {
        throw new Error("Create or select a tenant and client before connecting accounts.");
      }
      const payload = await apiRequest<OAuthInitiateResponse>(
        `/api/v1/tenants/${selectedTenantId}/clients/${selectedClientId}/accounts/${provider}/connect`,
        {
          method: "POST",
          accessToken,
          body: {
            redirect_uri: `${config.frontendBaseUrl}/integrations/${provider}/callback`,
          },
        },
      );
      window.location.assign(payload.authorization_url);
      return payload;
    },
    [accessToken, selectedClientId, selectedTenantId],
  );

  const refreshAccount = useCallback(
    async (accountId: string) => {
      if (!accessToken || !selectedTenantId) {
        throw new Error("Select a tenant before refreshing accounts.");
      }
      await apiRequest(`/api/v1/tenants/${selectedTenantId}/accounts/${accountId}/refresh`, {
        method: "POST",
        accessToken,
        body: {},
      });
      if (selectedClientId) {
        await fetchAccounts(selectedTenantId, selectedClientId);
      }
    },
    [accessToken, fetchAccounts, selectedClientId, selectedTenantId],
  );

  const disconnectAccount = useCallback(
    async (accountId: string) => {
      if (!accessToken || !selectedTenantId) {
        throw new Error("Select a tenant before disconnecting accounts.");
      }
      await apiRequest(`/api/v1/tenants/${selectedTenantId}/accounts/${accountId}`, {
        method: "DELETE",
        accessToken,
      });
      if (selectedClientId) {
        await fetchAccounts(selectedTenantId, selectedClientId);
      }
    },
    [accessToken, fetchAccounts, selectedClientId, selectedTenantId],
  );

  const runSimulatedAudit = useCallback(async () => {
    if (!accessToken || !selectedTenantId || !selectedClientId) {
      throw new Error("Select a tenant and client before running an audit.");
    }

    setIsRunningAudit(true);
    try {
      const platforms = defaultPlatforms(selectedClient, accounts);
      const response = await apiRequest<AuditRunResponse>("/api/v1/audits/run", {
        method: "POST",
        accessToken,
        body: {
          tenant_id: selectedTenantId,
          client_id: selectedClientId,
          command: "audit",
          business_context: {
            industry: selectedClient?.industry,
            business_type: selectedClient?.business_type,
            active_platforms: platforms,
            primary_goal: "Increase qualified conversions",
            geo_scope: "Primary growth market",
          },
          platform_inputs: [
            {
              platform: "google",
              exports: {
                spend: 5000,
                note: "Frontend initiated simulate run",
              },
            },
          ],
          force_simulation: true,
        },
      });
      window.localStorage.setItem(
        latestAuditStorageKey(selectedTenantId, selectedClientId),
        JSON.stringify(response),
      );
      setLatestAudit(response);
      return response;
    } finally {
      setIsRunningAudit(false);
    }
  }, [accessToken, accounts, selectedClient, selectedClientId, selectedTenantId]);

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      accounts,
      clients,
      createClient,
      createTenant,
      disconnectAccount,
      error,
      isBootstrapping,
      isRunningAudit,
      latestAudit,
      refreshAccount,
      refreshWorkspace,
      runSimulatedAudit,
      selectedClient,
      selectedClientId,
      selectedTenant,
      selectedTenantId,
      setSelectedClientId,
      setSelectedTenantId,
      startConnectFlow,
      tenants,
    }),
    [
      accounts,
      clients,
      createClient,
      createTenant,
      disconnectAccount,
      error,
      isBootstrapping,
      isRunningAudit,
      latestAudit,
      refreshAccount,
      refreshWorkspace,
      runSimulatedAudit,
      selectedClient,
      selectedClientId,
      selectedTenant,
      selectedTenantId,
      startConnectFlow,
      tenants,
    ],
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
};

export const useWorkspace = (): WorkspaceContextValue => {
  const context = useContext(WorkspaceContext);
  if (!context) {
    throw new Error("useWorkspace must be used within WorkspaceProvider.");
  }
  return context;
};
