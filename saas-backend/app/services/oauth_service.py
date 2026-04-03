from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import httpx
import jwt

from app.core.config import Settings
from app.models.connected_account import ConnectedAccountPlatform


GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/adwords",
    "openid",
    "email",
    "profile",
]
META_AUTH_URL = "https://www.facebook.com/v18.0/dialog/oauth"
META_TOKEN_URL = "https://graph.facebook.com/v18.0/oauth/access_token"
META_SCOPES = [
    "ads_management",
    "ads_read",
    "business_management",
    "email",
]


class OAuthConfigurationError(RuntimeError):
    """Raised when OAuth provider settings are missing or invalid."""


class OAuthExchangeError(RuntimeError):
    """Raised when a provider code exchange or refresh fails."""


@dataclass(frozen=True)
class OAuthInitiation:
    authorization_url: str
    state: str


@dataclass(frozen=True)
class TokenBundle:
    access_token: str
    refresh_token: str | None
    expires_at: datetime | None
    scopes: list[str]
    raw_payload: dict[str, Any]


@dataclass(frozen=True)
class ExternalConnectedAccount:
    platform: ConnectedAccountPlatform
    platform_account_id: str
    platform_account_name: str | None
    connection_label: str | None
    login_customer_id: str | None
    metadata: dict[str, Any]


@dataclass(frozen=True)
class OAuthCompletion:
    token_bundle: TokenBundle
    accounts: list[ExternalConnectedAccount]
    redirect_uri: str | None


class OAuthService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def create_state_token(
        self,
        *,
        state_id: UUID,
        user_id: UUID,
        tenant_id: UUID,
        client_id: UUID,
        platform: ConnectedAccountPlatform,
        redirect_uri: str | None,
        expires_at: datetime,
    ) -> str:
        if not self.settings.oauth_state_secret:
            raise OAuthConfigurationError("OAUTH_STATE_SECRET is required for OAuth flows.")

        payload = {
            "sid": str(state_id),
            "sub": str(user_id),
            "tenant_id": str(tenant_id),
            "client_id": str(client_id),
            "platform": platform.value,
            "redirect_uri": redirect_uri,
            "exp": int(expires_at.timestamp()),
        }
        return jwt.encode(payload, self.settings.oauth_state_secret, algorithm="HS256")

    def decode_state_token(self, token: str) -> dict[str, Any]:
        if not self.settings.oauth_state_secret:
            raise OAuthConfigurationError("OAUTH_STATE_SECRET is required for OAuth flows.")

        try:
            return jwt.decode(
                token,
                self.settings.oauth_state_secret,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
        except jwt.ExpiredSignatureError as exc:
            raise OAuthExchangeError("OAuth state token has expired.") from exc
        except jwt.InvalidTokenError as exc:
            raise OAuthExchangeError(f"Invalid OAuth state token: {exc}") from exc

    def build_authorization_url(
        self,
        *,
        platform: ConnectedAccountPlatform,
        state_token: str,
        redirect_uri: str | None,
    ) -> OAuthInitiation:
        if platform == ConnectedAccountPlatform.GOOGLE_ADS:
            auth_url = GOOGLE_AUTH_URL
            scopes = GOOGLE_SCOPES
            client_id = self._require_setting(self.settings.google_ads_client_id, "GOOGLE_ADS_CLIENT_ID")
            callback_uri = self._require_setting(
                self.settings.google_ads_redirect_uri,
                "GOOGLE_ADS_REDIRECT_URI",
            )
            params = {
                "client_id": client_id,
                "redirect_uri": callback_uri,
                "response_type": "code",
                "scope": " ".join(scopes),
                "access_type": "offline",
                "prompt": "consent",
                "state": state_token,
            }
        else:
            auth_url = META_AUTH_URL
            scopes = META_SCOPES
            client_id = self._require_setting(self.settings.meta_app_id, "META_APP_ID")
            callback_uri = self._require_setting(self.settings.meta_redirect_uri, "META_REDIRECT_URI")
            params = {
                "client_id": client_id,
                "redirect_uri": callback_uri,
                "response_type": "code",
                "scope": ",".join(scopes),
                "state": state_token,
            }

        if redirect_uri:
            params["state"] = state_token

        return OAuthInitiation(
            authorization_url=f"{auth_url}?{urllib.parse.urlencode(params)}",
            state=state_token,
        )

    async def complete_oauth(
        self,
        *,
        platform: ConnectedAccountPlatform,
        code: str,
        redirect_uri: str | None,
    ) -> OAuthCompletion:
        if platform == ConnectedAccountPlatform.GOOGLE_ADS:
            return await self._complete_google_oauth(code=code, redirect_uri=redirect_uri)
        return await self._complete_meta_oauth(code=code, redirect_uri=redirect_uri)

    async def refresh_token(
        self,
        *,
        platform: ConnectedAccountPlatform,
        refresh_token: str | None,
    ) -> TokenBundle:
        if platform == ConnectedAccountPlatform.GOOGLE_ADS:
            return await self._refresh_google_token(refresh_token=refresh_token)
        return await self._refresh_meta_token(refresh_token=refresh_token)

    async def _complete_google_oauth(self, *, code: str, redirect_uri: str | None) -> OAuthCompletion:
        client_id = self._require_setting(self.settings.google_ads_client_id, "GOOGLE_ADS_CLIENT_ID")
        client_secret = self._require_setting(
            self.settings.google_ads_client_secret,
            "GOOGLE_ADS_CLIENT_SECRET",
        )
        callback_uri = self._require_setting(
            self.settings.google_ads_redirect_uri,
            "GOOGLE_ADS_REDIRECT_URI",
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            token_response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": callback_uri,
                },
            )
            if token_response.status_code != 200:
                raise OAuthExchangeError(f"Google token exchange failed: {token_response.text}")
            tokens = token_response.json()

            access_token = tokens.get("access_token")
            if not access_token:
                raise OAuthExchangeError("Google token response did not include an access token.")

            userinfo = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            identity = userinfo.json() if userinfo.status_code == 200 else {}

        expires_in = int(tokens.get("expires_in", 3600))
        token_bundle = TokenBundle(
            access_token=access_token,
            refresh_token=tokens.get("refresh_token"),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
            scopes=GOOGLE_SCOPES,
            raw_payload=tokens,
        )
        accounts = await self._fetch_google_accounts(
            access_token=access_token,
            oauth_email=identity.get("email"),
        )
        return OAuthCompletion(token_bundle=token_bundle, accounts=accounts, redirect_uri=redirect_uri)

    async def _complete_meta_oauth(self, *, code: str, redirect_uri: str | None) -> OAuthCompletion:
        app_id = self._require_setting(self.settings.meta_app_id, "META_APP_ID")
        app_secret = self._require_setting(self.settings.meta_app_secret, "META_APP_SECRET")
        callback_uri = self._require_setting(self.settings.meta_redirect_uri, "META_REDIRECT_URI")

        async with httpx.AsyncClient(timeout=30.0) as client:
            token_response = await client.get(
                META_TOKEN_URL,
                params={
                    "client_id": app_id,
                    "client_secret": app_secret,
                    "code": code,
                    "redirect_uri": callback_uri,
                },
            )
            if token_response.status_code != 200:
                raise OAuthExchangeError(f"Meta token exchange failed: {token_response.text}")
            short_lived = token_response.json().get("access_token")
            if not short_lived:
                raise OAuthExchangeError("Meta token response did not include an access token.")

            long_lived_response = await client.get(
                META_TOKEN_URL,
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": app_id,
                    "client_secret": app_secret,
                    "fb_exchange_token": short_lived,
                },
            )
            if long_lived_response.status_code == 200:
                token_payload = long_lived_response.json()
                access_token = token_payload.get("access_token", short_lived)
                expires_in = int(token_payload.get("expires_in", 5184000))
            else:
                token_payload = token_response.json()
                access_token = short_lived
                expires_in = int(token_payload.get("expires_in", 3600))

            me_response = await client.get(
                "https://graph.facebook.com/v18.0/me",
                params={
                    "fields": "id,name,email",
                    "access_token": access_token,
                },
            )
            identity = me_response.json() if me_response.status_code == 200 else {}
            ad_accounts = await client.get(
                "https://graph.facebook.com/v18.0/me/adaccounts",
                params={
                    "fields": "id,account_id,name,currency,timezone_name",
                    "access_token": access_token,
                },
            )
            account_payload = ad_accounts.json() if ad_accounts.status_code == 200 else {}

        token_bundle = TokenBundle(
            access_token=access_token,
            refresh_token=access_token,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
            scopes=META_SCOPES,
            raw_payload=token_payload,
        )
        accounts = self._normalize_meta_accounts(
            account_payload=account_payload,
            identity=identity,
        )
        return OAuthCompletion(token_bundle=token_bundle, accounts=accounts, redirect_uri=redirect_uri)

    async def _refresh_google_token(self, *, refresh_token: str | None) -> TokenBundle:
        if not refresh_token:
            raise OAuthExchangeError("Google Ads account does not have a refresh token.")

        client_id = self._require_setting(self.settings.google_ads_client_id, "GOOGLE_ADS_CLIENT_ID")
        client_secret = self._require_setting(
            self.settings.google_ads_client_secret,
            "GOOGLE_ADS_CLIENT_SECRET",
        )
        async with httpx.AsyncClient(timeout=30.0) as client:
            token_response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
        if token_response.status_code != 200:
            raise OAuthExchangeError(f"Google token refresh failed: {token_response.text}")

        payload = token_response.json()
        access_token = payload.get("access_token")
        if not access_token:
            raise OAuthExchangeError("Google refresh response did not include an access token.")

        expires_in = int(payload.get("expires_in", 3600))
        return TokenBundle(
            access_token=access_token,
            refresh_token=payload.get("refresh_token", refresh_token),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
            scopes=GOOGLE_SCOPES,
            raw_payload=payload,
        )

    async def _refresh_meta_token(self, *, refresh_token: str | None) -> TokenBundle:
        if not refresh_token:
            raise OAuthExchangeError("Meta account requires a reconnect because no long-lived token is stored.")

        app_id = self._require_setting(self.settings.meta_app_id, "META_APP_ID")
        app_secret = self._require_setting(self.settings.meta_app_secret, "META_APP_SECRET")
        async with httpx.AsyncClient(timeout=30.0) as client:
            token_response = await client.get(
                META_TOKEN_URL,
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": app_id,
                    "client_secret": app_secret,
                    "fb_exchange_token": refresh_token,
                },
            )

        if token_response.status_code != 200:
            raise OAuthExchangeError(f"Meta token refresh failed: {token_response.text}")

        payload = token_response.json()
        access_token = payload.get("access_token")
        if not access_token:
            raise OAuthExchangeError("Meta refresh response did not include an access token.")

        expires_in = int(payload.get("expires_in", 5184000))
        return TokenBundle(
            access_token=access_token,
            refresh_token=access_token,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
            scopes=META_SCOPES,
            raw_payload=payload,
        )

    async def _fetch_google_accounts(
        self,
        *,
        access_token: str,
        oauth_email: str | None,
    ) -> list[ExternalConnectedAccount]:
        developer_token = self.settings.google_ads_developer_token
        accounts: list[ExternalConnectedAccount] = []
        if developer_token:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    "https://googleads.googleapis.com/v15/customers:listAccessibleCustomers",
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "developer-token": developer_token,
                    },
                )
            if response.status_code == 200:
                for resource_name in response.json().get("resourceNames", []):
                    customer_id = resource_name.split("/")[-1]
                    accounts.append(
                        ExternalConnectedAccount(
                            platform=ConnectedAccountPlatform.GOOGLE_ADS,
                            platform_account_id=customer_id,
                            platform_account_name=f"Google Ads {customer_id}",
                            connection_label=oauth_email,
                            login_customer_id=customer_id,
                            metadata={
                                "resource_name": resource_name,
                                "oauth_email": oauth_email,
                            },
                        )
                    )

        if accounts:
            return accounts

        fallback_id = oauth_email or f"google-oauth-{int(datetime.now(timezone.utc).timestamp())}"
        return [
            ExternalConnectedAccount(
                platform=ConnectedAccountPlatform.GOOGLE_ADS,
                platform_account_id=fallback_id,
                platform_account_name=oauth_email or "Google Ads OAuth Connection",
                connection_label=oauth_email,
                login_customer_id=None,
                metadata={"oauth_email": oauth_email},
            )
        ]

    def _normalize_meta_accounts(
        self,
        *,
        account_payload: dict[str, Any],
        identity: dict[str, Any],
    ) -> list[ExternalConnectedAccount]:
        entries = account_payload.get("data") if isinstance(account_payload, dict) else None
        accounts: list[ExternalConnectedAccount] = []
        if isinstance(entries, list):
            for entry in entries:
                account_id = str(entry.get("account_id") or entry.get("id"))
                if not account_id:
                    continue
                accounts.append(
                    ExternalConnectedAccount(
                        platform=ConnectedAccountPlatform.META_ADS,
                        platform_account_id=account_id,
                        platform_account_name=entry.get("name") or f"Meta Ads {account_id}",
                        connection_label=identity.get("name"),
                        login_customer_id=None,
                        metadata={
                            "graph_id": entry.get("id"),
                            "currency": entry.get("currency"),
                            "timezone_name": entry.get("timezone_name"),
                            "facebook_user_id": identity.get("id"),
                            "facebook_email": identity.get("email"),
                        },
                    )
                )
        if accounts:
            return accounts

        fb_id = str(identity.get("id") or f"meta-oauth-{int(datetime.now(timezone.utc).timestamp())}")
        return [
            ExternalConnectedAccount(
                platform=ConnectedAccountPlatform.META_ADS,
                platform_account_id=fb_id,
                platform_account_name=identity.get("name") or "Meta Ads OAuth Connection",
                connection_label=identity.get("email") or identity.get("name"),
                login_customer_id=None,
                metadata={
                    "facebook_user_id": identity.get("id"),
                    "facebook_email": identity.get("email"),
                },
            )
        ]

    @staticmethod
    def default_state_expiry() -> datetime:
        return datetime.now(timezone.utc) + timedelta(minutes=15)

    @staticmethod
    def _require_setting(value: str | None, env_name: str) -> str:
        if not value:
            raise OAuthConfigurationError(f"{env_name} must be configured before this OAuth flow can be used.")
        return value
