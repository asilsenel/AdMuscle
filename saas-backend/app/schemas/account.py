from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


OAuthProviderName = Literal["google", "meta"]


class OAuthInitiateRequest(BaseModel):
    redirect_uri: str | None = Field(default=None, max_length=1024)


class OAuthInitiateResponse(BaseModel):
    authorization_url: str
    state: str
    provider: OAuthProviderName
    tenant_id: UUID
    client_id: UUID


class ConnectedAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    client_id: UUID
    platform: str
    status: str
    platform_account_id: str
    platform_account_name: str | None
    connection_label: str | None
    login_customer_id: str | None
    scopes: list[str]
    token_expires_at: datetime | None
    last_refreshed_at: datetime | None
    disconnected_at: datetime | None
    last_error: str | None
    metadata: dict
    created_at: datetime
    updated_at: datetime


class ConnectedAccountListResponse(BaseModel):
    accounts: list[ConnectedAccountResponse]


class OAuthCallbackResponse(BaseModel):
    success: bool
    provider: OAuthProviderName
    tenant_id: UUID
    client_id: UUID
    connected_accounts: list[ConnectedAccountResponse]
    redirect_uri: str | None
    message: str


class TokenRefreshResponse(BaseModel):
    success: bool
    account: ConnectedAccountResponse
    message: str


class DisconnectResponse(BaseModel):
    success: bool
    account_id: UUID
    status: str
