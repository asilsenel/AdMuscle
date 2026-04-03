from __future__ import annotations

from collections.abc import Generator, Iterable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import ExpiredSignatureError, InvalidTokenError, PyJWKClient
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.client import Client
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership, TenantMembershipRole, TenantMembershipStatus
from app.services.claude_ads_runner import ClaudeAdsRunner
from app.services.oauth_service import OAuthService
from app.services.storage import StorageService
from app.services.token_vault import TokenVault, get_token_vault
from app.services.workspace_handoff import WorkspaceManager


security = HTTPBearer(auto_error=False)
TENANT_WRITE_ROLES = {
    TenantMembershipRole.OWNER,
    TenantMembershipRole.ADMIN,
    TenantMembershipRole.MANAGER,
}


@dataclass(frozen=True)
class AuthenticatedAgencyUser:
    user_id: UUID
    role: str
    claims: dict[str, Any]
    access_token: str


@dataclass(frozen=True)
class TenantAccessContext:
    tenant: Tenant
    membership: TenantMembership


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> AuthenticatedAgencyUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    token = credentials.credentials
    claims = _decode_supabase_access_token(token)
    subject = claims.get("sub")
    if not subject:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Supabase token is missing the subject claim.",
        )

    try:
        user_id = UUID(str(subject))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Supabase token subject is not a UUID.",
        ) from exc

    return AuthenticatedAgencyUser(
        user_id=user_id,
        role=str(claims.get("role", "authenticated")),
        claims=claims,
        access_token=token,
    )


def get_db(
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
) -> Generator[Session, None, None]:
    db = SessionLocal()
    db.info["jwt_claims"] = current_user.claims
    try:
        yield db
    finally:
        db.close()


def list_accessible_tenants(*, db: Session, current_user: AuthenticatedAgencyUser) -> list[TenantMembership]:
    stmt = (
        select(TenantMembership)
        .options(selectinload(TenantMembership.tenant))
        .where(TenantMembership.user_id == current_user.user_id)
        .where(TenantMembership.status == TenantMembershipStatus.ACTIVE)
    )
    return list(db.scalars(stmt))


def require_tenant_access(
    *,
    db: Session,
    current_user: AuthenticatedAgencyUser,
    tenant_id: UUID,
    allowed_roles: Iterable[TenantMembershipRole] | None = None,
) -> TenantAccessContext:
    stmt = (
        select(TenantMembership)
        .options(selectinload(TenantMembership.tenant))
        .where(TenantMembership.tenant_id == tenant_id)
        .where(TenantMembership.user_id == current_user.user_id)
        .where(TenantMembership.status == TenantMembershipStatus.ACTIVE)
    )
    membership = db.scalar(stmt)
    if membership is None or membership.tenant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found or not accessible to the authenticated user.",
        )

    if allowed_roles is not None and membership.role not in set(allowed_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated user does not have permission for this tenant action.",
        )

    return TenantAccessContext(tenant=membership.tenant, membership=membership)


def require_client_in_tenant(*, db: Session, tenant_id: UUID, client_id: UUID) -> Client:
    stmt = select(Client).where(Client.id == client_id).where(Client.tenant_id == tenant_id)
    client = db.scalar(stmt)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found for the requested tenant.",
        )
    return client


@lru_cache(maxsize=1)
def get_storage_service() -> StorageService:
    return StorageService(settings=get_settings())


@lru_cache(maxsize=1)
def get_workspace_manager() -> WorkspaceManager:
    settings = get_settings()
    return WorkspaceManager(settings=settings, storage_service=get_storage_service())


@lru_cache(maxsize=1)
def get_claude_ads_runner() -> ClaudeAdsRunner:
    settings = get_settings()
    return ClaudeAdsRunner(
        settings=settings,
        storage_service=get_storage_service(),
        workspace_manager=get_workspace_manager(),
    )


@lru_cache(maxsize=1)
def get_oauth_service() -> OAuthService:
    return OAuthService(settings=get_settings())


def get_token_vault_service() -> TokenVault:
    return get_token_vault()


@lru_cache(maxsize=1)
def get_supabase_jwks_client() -> PyJWKClient:
    settings = get_settings()
    return PyJWKClient(f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json")


def _decode_supabase_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()

    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Supabase access token header: {exc}",
        ) from exc

    algorithm = str(header.get("alg", "")).upper()

    try:
        if algorithm == "HS256":
            return jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )

        if algorithm in {"RS256", "ES256"}:
            signing_key = get_supabase_jwks_client().get_signing_key_from_jwt(token).key
            return jwt.decode(
                token,
                signing_key,
                algorithms=[algorithm],
                options={"verify_aud": False},
            )
    except ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Supabase access token has expired.",
        ) from exc
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Supabase access token: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Unable to verify Supabase access token: {exc}",
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=(
            "Unsupported Supabase access token algorithm. "
            f"Expected HS256, RS256, or ES256 but received {algorithm or 'unknown'}."
        ),
    )
