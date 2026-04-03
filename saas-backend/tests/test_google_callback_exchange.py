from __future__ import annotations

import json
import os
import sys
import time
import webbrowser
from typing import Any

import jwt

from oauth_smoke_utils import (
    authenticate_test_user,
    query_table_rows,
    request_api,
    require_env,
    resolve_client_id,
    resolve_tenant_id,
)


DEFAULT_TIMEOUT_SECONDS = 300
DEFAULT_POLL_SECONDS = 5


def main() -> int:
    supabase, access_token, user_id, api_base_url, api_v1_prefix = authenticate_test_user()
    print(f"Authenticated Supabase user: {user_id}")

    tenants_payload = request_api(
        method="GET",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants",
    )
    print("GET /tenants response:")
    print(json.dumps(tenants_payload, indent=2))

    tenant_id = resolve_tenant_id(
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        tenants_payload=tenants_payload,
    )
    print(f"Using tenant_id: {tenant_id}")

    client_id = resolve_client_id(
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        tenant_id=tenant_id,
    )
    print(f"Using client_id: {client_id}")

    accounts_before = request_api(
        method="GET",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants/{tenant_id}/clients/{client_id}/accounts",
    )
    print("GET /accounts before OAuth response:")
    print(json.dumps(accounts_before, indent=2))

    connect_payload = request_api(
        method="POST",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants/{tenant_id}/clients/{client_id}/accounts/google/connect",
        json_body={},
    )
    print("POST /accounts/google/connect response:")
    print(json.dumps(connect_payload, indent=2))

    state_token = str(connect_payload["state"])
    state_claims = decode_state_token(state_token)
    state_id = str(state_claims["sid"])
    authorization_url = str(connect_payload["authorization_url"])

    print("Open the Google authorization URL and complete consent in the browser.")
    print(authorization_url)
    if os.getenv("AUTO_OPEN_BROWSER", "").strip().lower() in {"1", "true", "yes", "on"}:
        webbrowser.open(authorization_url)

    input("Press Enter after the browser callback finishes to begin polling the backend state...")

    oauth_state = wait_for_consumed_state(
        supabase=supabase,
        state_id=state_id,
        timeout_seconds=int(os.getenv("OAUTH_CALLBACK_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)),
        poll_seconds=int(os.getenv("OAUTH_CALLBACK_POLL_SECONDS", DEFAULT_POLL_SECONDS)),
    )
    print("Consumed oauth_connection_states row:")
    print(json.dumps(oauth_state, indent=2))

    accounts_after = request_api(
        method="GET",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants/{tenant_id}/clients/{client_id}/accounts",
    )
    print("GET /accounts after OAuth response:")
    print(json.dumps(accounts_after, indent=2))

    validate_callback_completion(
        accounts_before=accounts_before,
        accounts_after=accounts_after,
        tenant_id=tenant_id,
        client_id=client_id,
    )
    print("Google OAuth callback exchange test completed successfully.")
    return 0


def decode_state_token(token: str) -> dict[str, Any]:
    secret = require_env("OAUTH_STATE_SECRET")
    claims = jwt.decode(token, secret, algorithms=["HS256"], options={"verify_aud": False})
    if "sid" not in claims:
        raise RuntimeError("OAuth state token did not include sid.")
    return claims


def wait_for_consumed_state(
    *,
    supabase,
    state_id: str,
    timeout_seconds: int,
    poll_seconds: int,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_seconds
    last_row: dict[str, Any] | None = None

    while time.monotonic() < deadline:
        rows = query_table_rows(
            supabase=supabase,
            table_name="oauth_connection_states",
            filters={"id": state_id},
            columns="id,tenant_id,client_id,platform,redirect_uri,expires_at,consumed_at,created_at",
        )
        if rows:
            last_row = rows[0]
            if last_row.get("consumed_at"):
                return last_row
        time.sleep(max(1, poll_seconds))

    raise RuntimeError(
        "Timed out waiting for oauth_connection_states.consumed_at to be set. "
        f"Last row: {json.dumps(last_row, indent=2) if last_row else 'not found'}"
    )


def validate_callback_completion(
    *,
    accounts_before: dict[str, Any],
    accounts_after: dict[str, Any],
    tenant_id: str,
    client_id: str,
) -> None:
    before_ids = {str(item["id"]) for item in accounts_before.get("accounts", [])}
    google_accounts = [
        item
        for item in accounts_after.get("accounts", [])
        if item.get("platform") == "google_ads" and item.get("status") == "active"
    ]
    if not google_accounts:
        raise RuntimeError("OAuth callback completed, but no active google_ads connected account is visible.")

    for account in google_accounts:
        if str(account.get("tenant_id")) != tenant_id:
            raise RuntimeError(f"Connected account tenant mismatch: {account.get('tenant_id')} != {tenant_id}")
        if str(account.get("client_id")) != client_id:
            raise RuntimeError(f"Connected account client mismatch: {account.get('client_id')} != {client_id}")

    after_ids = {str(item["id"]) for item in google_accounts}
    if before_ids and after_ids.issubset(before_ids):
        print("No new connected account row was added; an existing Google account was updated in place.")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Google OAuth callback exchange test failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
