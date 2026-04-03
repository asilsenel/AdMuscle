from __future__ import annotations

import json
import sys
from datetime import datetime

from oauth_smoke_utils import (
    authenticate_test_user,
    query_table_rows,
    request_api,
    resolve_client_id,
    resolve_tenant_id,
)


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
    tenant_id = resolve_tenant_id(
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        tenants_payload=tenants_payload,
    )
    client_id = resolve_client_id(
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        tenant_id=tenant_id,
    )

    accounts_payload = request_api(
        method="GET",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants/{tenant_id}/clients/{client_id}/accounts",
    )
    print("GET /accounts response:")
    print(json.dumps(accounts_payload, indent=2))

    account = select_google_account(accounts_payload)
    before_last_refreshed_at = parse_iso_datetime(account.get("last_refreshed_at"))
    account_id = str(account["id"])
    print(f"Refreshing connected account: {account_id}")

    refresh_payload = request_api(
        method="POST",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants/{tenant_id}/accounts/{account_id}/refresh",
        json_body={},
    )
    print("POST /accounts/{account_id}/refresh response:")
    print(json.dumps(refresh_payload, indent=2))

    validate_refresh_response(refresh_payload=refresh_payload, account_id=account_id, before_last_refreshed_at=before_last_refreshed_at)

    db_rows = query_table_rows(
        supabase=supabase,
        table_name="connected_accounts",
        filters={"id": account_id},
        columns="id,status,token_expires_at,last_refreshed_at,updated_at",
    )
    print("Supabase connected_accounts row after refresh:")
    print(json.dumps(db_rows, indent=2))
    if not db_rows:
        raise RuntimeError(f"Connected account {account_id} was not found in Supabase after refresh.")
    if db_rows[0].get("status") != "active":
        raise RuntimeError(f"Connected account {account_id} is not active after refresh.")

    print("Google token refresh smoke test completed successfully.")
    return 0


def select_google_account(accounts_payload: dict) -> dict:
    google_accounts = [
        item
        for item in accounts_payload.get("accounts", [])
        if item.get("platform") == "google_ads" and item.get("status") != "disconnected"
    ]
    if not google_accounts:
        raise RuntimeError(
            "No refreshable google_ads account was returned by the API. Run tests/test_google_callback_exchange.py first."
        )
    google_accounts.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
    return google_accounts[0]


def validate_refresh_response(
    *,
    refresh_payload: dict,
    account_id: str,
    before_last_refreshed_at: datetime | None,
) -> None:
    if refresh_payload.get("success") is not True:
        raise RuntimeError("Refresh response did not report success=true.")

    account = refresh_payload.get("account", {})
    if str(account.get("id")) != account_id:
        raise RuntimeError(f"Refresh response account id mismatch: {account.get('id')} != {account_id}")
    if account.get("status") != "active":
        raise RuntimeError(f"Refresh response status mismatch: {account.get('status')}")
    if not account.get("token_expires_at"):
        raise RuntimeError("Refresh response did not include token_expires_at.")
    after_last_refreshed_at = parse_iso_datetime(account.get("last_refreshed_at"))
    if after_last_refreshed_at is None:
        raise RuntimeError("Refresh response did not include last_refreshed_at.")
    if before_last_refreshed_at and after_last_refreshed_at <= before_last_refreshed_at:
        raise RuntimeError(
            "last_refreshed_at did not advance during refresh. "
            f"before={before_last_refreshed_at.isoformat()} after={after_last_refreshed_at.isoformat()}"
        )


def parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    return datetime.fromisoformat(normalized)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Google token refresh smoke test failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
