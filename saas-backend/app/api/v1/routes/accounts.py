from __future__ import annotations

import uuid
from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    TENANT_WRITE_ROLES,
    AuthenticatedAgencyUser,
    get_current_user,
    get_db,
    get_oauth_service,
    get_token_vault_service,
    require_client_in_tenant,
    require_tenant_access,
)
from app.db.session import SessionLocal
from app.models.client import Client
from app.models.connected_account import ConnectedAccount, ConnectedAccountPlatform, ConnectedAccountStatus
from app.models.oauth_state import OAuthConnectionState
from app.models.tenant import Tenant
from app.schemas.account import (
    ConnectedAccountListResponse,
    ConnectedAccountResponse,
    DisconnectResponse,
    OAuthCallbackResponse,
    OAuthInitiateRequest,
    OAuthInitiateResponse,
    TokenRefreshResponse,
)
from app.services.oauth_service import OAuthCompletion, OAuthConfigurationError, OAuthExchangeError, OAuthService
from app.services.token_vault import TokenVault


router = APIRouter()


@router.get("/tenants/{tenant_id}/clients/{client_id}/accounts", response_model=ConnectedAccountListResponse)
def list_connected_accounts(
    tenant_id: uuid.UUID,
    client_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
) -> ConnectedAccountListResponse:
    require_tenant_access(db=db, current_user=current_user, tenant_id=tenant_id)
    require_client_in_tenant(db=db, tenant_id=tenant_id, client_id=client_id)
    stmt = (
        select(ConnectedAccount)
        .where(ConnectedAccount.tenant_id == tenant_id)
        .where(ConnectedAccount.client_id == client_id)
        .order_by(ConnectedAccount.platform.asc(), ConnectedAccount.platform_account_name.asc())
    )
    accounts = list(db.scalars(stmt))
    return ConnectedAccountListResponse(accounts=[_serialize_account(item) for item in accounts])


@router.post(
    "/tenants/{tenant_id}/clients/{client_id}/accounts/{provider}/connect",
    response_model=OAuthInitiateResponse,
    status_code=status.HTTP_201_CREATED,
)
def initiate_account_connection(
    tenant_id: uuid.UUID,
    client_id: uuid.UUID,
    provider: str,
    request: OAuthInitiateRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
    oauth_service: OAuthService = Depends(get_oauth_service),
) -> OAuthInitiateResponse:
    platform = _provider_to_platform(provider)
    require_tenant_access(
        db=db,
        current_user=current_user,
        tenant_id=tenant_id,
        allowed_roles=TENANT_WRITE_ROLES,
    )
    require_client_in_tenant(db=db, tenant_id=tenant_id, client_id=client_id)

    oauth_state = OAuthConnectionState(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        client_id=client_id,
        user_id=current_user.user_id,
        platform=platform,
        redirect_uri=request.redirect_uri,
        expires_at=oauth_service.default_state_expiry(),
    )
    db.add(oauth_state)
    db.commit()

    state_token = oauth_service.create_state_token(
        state_id=oauth_state.id,
        user_id=current_user.user_id,
        tenant_id=tenant_id,
        client_id=client_id,
        platform=platform,
        redirect_uri=request.redirect_uri,
        expires_at=oauth_state.expires_at,
    )
    try:
        initiation = oauth_service.build_authorization_url(
            platform=platform,
            state_token=state_token,
            redirect_uri=request.redirect_uri,
        )
    except OAuthConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return OAuthInitiateResponse(
        authorization_url=initiation.authorization_url,
        state=initiation.state,
        provider=_platform_to_provider(platform),
        tenant_id=tenant_id,
        client_id=client_id,
    )


@router.get("/oauth/{provider}/callback", response_model=OAuthCallbackResponse)
async def oauth_callback(
    provider: str,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
    oauth_service: OAuthService = Depends(get_oauth_service),
    token_vault: TokenVault = Depends(get_token_vault_service),
):
    platform = _provider_to_platform(provider)
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"OAuth error: {error} - {error_description or ''}".strip(),
        )
    if not code or not state:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing code or state parameter.")

    try:
        state_payload = oauth_service.decode_state_token(state)
    except OAuthConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except OAuthExchangeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    state_id = _uuid_from_payload(state_payload, "sid")
    tenant_id = _uuid_from_payload(state_payload, "tenant_id")
    client_id = _uuid_from_payload(state_payload, "client_id")
    user_id = _uuid_from_payload(state_payload, "sub")
    redirect_uri = state_payload.get("redirect_uri")
    if state_payload.get("platform") != platform.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth state platform mismatch.")

    with SessionLocal() as db:
        oauth_state = db.get(OAuthConnectionState, state_id)
        if oauth_state is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OAuth state not found.")
        if oauth_state.consumed_at is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="OAuth state has already been consumed.")
        if oauth_state.expires_at < datetime.now(timezone.utc):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth state has expired.")
        if oauth_state.user_id != user_id or oauth_state.tenant_id != tenant_id or oauth_state.client_id != client_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth state context mismatch.")

        tenant = db.get(Tenant, tenant_id)
        client = db.get(Client, client_id)
        if tenant is None or client is None or client.tenant_id != tenant.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant or client not found.")

        try:
            completion = await oauth_service.complete_oauth(
                platform=platform,
                code=code,
                redirect_uri=redirect_uri,
            )
        except OAuthConfigurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except OAuthExchangeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        connected_accounts = _upsert_connected_accounts(
            db=db,
            tenant_id=tenant_id,
            client_id=client_id,
            user_id=user_id,
            completion=completion,
            token_vault=token_vault,
        )
        oauth_state.consumed_at = datetime.now(timezone.utc)
        db.add(oauth_state)
        db.commit()
        for account in connected_accounts:
            db.refresh(account)

        payload = OAuthCallbackResponse(
            success=True,
            provider=_platform_to_provider(platform),
            tenant_id=tenant_id,
            client_id=client_id,
            connected_accounts=[_serialize_account(item) for item in connected_accounts],
            redirect_uri=redirect_uri,
            message=f"Connected {len(connected_accounts)} {provider} account(s).",
        )
        if redirect_uri:
            query = urlencode(
                {
                    "success": "true",
                    "tenant_id": str(tenant_id),
                    "client_id": str(client_id),
                    "provider": provider,
                    "connected": len(connected_accounts),
                }
            )
            return RedirectResponse(url=f"{redirect_uri}?{query}")
        return payload


@router.post("/tenants/{tenant_id}/accounts/{account_id}/refresh", response_model=TokenRefreshResponse)
async def refresh_connected_account(
    tenant_id: uuid.UUID,
    account_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
    oauth_service: OAuthService = Depends(get_oauth_service),
    token_vault: TokenVault = Depends(get_token_vault_service),
) -> TokenRefreshResponse:
    require_tenant_access(
        db=db,
        current_user=current_user,
        tenant_id=tenant_id,
        allowed_roles=TENANT_WRITE_ROLES,
    )
    account = _get_connected_account(db=db, tenant_id=tenant_id, account_id=account_id)
    refresh_secret = token_vault.decrypt(account.refresh_token_encrypted)
    try:
        token_bundle = await oauth_service.refresh_token(
            platform=account.platform,
            refresh_token=refresh_secret,
        )
    except OAuthConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except OAuthExchangeError as exc:
        account.status = ConnectedAccountStatus.REAUTH_REQUIRED
        account.last_error = str(exc)
        db.add(account)
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    account.access_token_encrypted = token_vault.encrypt(token_bundle.access_token)
    account.refresh_token_encrypted = token_vault.encrypt(token_bundle.refresh_token) if token_bundle.refresh_token else account.refresh_token_encrypted
    account.token_expires_at = token_bundle.expires_at
    account.last_refreshed_at = datetime.now(timezone.utc)
    account.status = ConnectedAccountStatus.ACTIVE
    account.last_error = None
    db.add(account)
    db.commit()
    db.refresh(account)
    return TokenRefreshResponse(
        success=True,
        account=_serialize_account(account),
        message="Connected account token refreshed successfully.",
    )


@router.delete("/tenants/{tenant_id}/accounts/{account_id}", response_model=DisconnectResponse)
def disconnect_connected_account(
    tenant_id: uuid.UUID,
    account_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
) -> DisconnectResponse:
    require_tenant_access(
        db=db,
        current_user=current_user,
        tenant_id=tenant_id,
        allowed_roles=TENANT_WRITE_ROLES,
    )
    account = _get_connected_account(db=db, tenant_id=tenant_id, account_id=account_id)
    account.status = ConnectedAccountStatus.DISCONNECTED
    account.disconnected_at = datetime.now(timezone.utc)
    account.access_token_encrypted = None
    account.refresh_token_encrypted = None
    account.last_error = None
    db.add(account)
    db.commit()
    return DisconnectResponse(success=True, account_id=account.id, status=account.status.value)


def _upsert_connected_accounts(
    *,
    db: Session,
    tenant_id: uuid.UUID,
    client_id: uuid.UUID,
    user_id: uuid.UUID,
    completion: OAuthCompletion,
    token_vault: TokenVault,
) -> list[ConnectedAccount]:
    encrypted_access = token_vault.encrypt(completion.token_bundle.access_token)
    encrypted_refresh = token_vault.encrypt(completion.token_bundle.refresh_token)
    accounts: list[ConnectedAccount] = []
    for external in completion.accounts:
        stmt = (
            select(ConnectedAccount)
            .where(ConnectedAccount.tenant_id == tenant_id)
            .where(ConnectedAccount.client_id == client_id)
            .where(ConnectedAccount.platform == external.platform)
            .where(ConnectedAccount.platform_account_id == external.platform_account_id)
        )
        account = db.scalar(stmt)
        if account is None:
            account = ConnectedAccount(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                client_id=client_id,
                platform=external.platform,
                status=ConnectedAccountStatus.ACTIVE,
                platform_account_id=external.platform_account_id,
                platform_account_name=external.platform_account_name,
                connection_label=external.connection_label,
                login_customer_id=external.login_customer_id,
                scopes=completion.token_bundle.scopes,
                connected_by=user_id,
                account_metadata=external.metadata,
            )
        else:
            account.platform_account_name = external.platform_account_name
            account.connection_label = external.connection_label
            account.login_customer_id = external.login_customer_id
            account.account_metadata = external.metadata

        account.status = ConnectedAccountStatus.ACTIVE
        account.access_token_encrypted = encrypted_access
        account.refresh_token_encrypted = encrypted_refresh
        account.token_expires_at = completion.token_bundle.expires_at
        account.last_refreshed_at = datetime.now(timezone.utc)
        account.disconnected_at = None
        account.last_error = None
        account.scopes = completion.token_bundle.scopes
        db.add(account)
        accounts.append(account)
    return accounts


def _get_connected_account(*, db: Session, tenant_id: uuid.UUID, account_id: uuid.UUID) -> ConnectedAccount:
    stmt = (
        select(ConnectedAccount)
        .where(ConnectedAccount.id == account_id)
        .where(ConnectedAccount.tenant_id == tenant_id)
    )
    account = db.scalar(stmt)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connected account not found.")
    return account


def _serialize_account(account: ConnectedAccount) -> ConnectedAccountResponse:
    return ConnectedAccountResponse(
        id=account.id,
        tenant_id=account.tenant_id,
        client_id=account.client_id,
        platform=account.platform.value,
        status=account.status.value,
        platform_account_id=account.platform_account_id,
        platform_account_name=account.platform_account_name,
        connection_label=account.connection_label,
        login_customer_id=account.login_customer_id,
        scopes=account.scopes,
        token_expires_at=account.token_expires_at,
        last_refreshed_at=account.last_refreshed_at,
        disconnected_at=account.disconnected_at,
        last_error=account.last_error,
        metadata=account.account_metadata,
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


def _provider_to_platform(provider: str) -> ConnectedAccountPlatform:
    if provider == "google":
        return ConnectedAccountPlatform.GOOGLE_ADS
    if provider == "meta":
        return ConnectedAccountPlatform.META_ADS
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unsupported OAuth provider.")


def _platform_to_provider(platform: ConnectedAccountPlatform) -> str:
    if platform == ConnectedAccountPlatform.GOOGLE_ADS:
        return "google"
    return "meta"


def _uuid_from_payload(payload: dict[str, str], key: str) -> uuid.UUID:
    value = payload.get(key)
    if not value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"OAuth state missing {key}.")
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"OAuth state {key} is invalid.") from exc
