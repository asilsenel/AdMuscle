from __future__ import annotations

import json
import sys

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

    api_accounts = request_api(
        method="GET",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants/{tenant_id}/clients/{client_id}/accounts",
    )
    print("GET /accounts response:")
    print(json.dumps(api_accounts, indent=2))

    db_accounts = query_table_rows(
        supabase=supabase,
        table_name="connected_accounts",
        filters={
            "tenant_id": tenant_id,
            "client_id": client_id,
            "platform": "google_ads",
        },
        columns="id,tenant_id,client_id,platform,status,platform_account_id,platform_account_name,login_customer_id,metadata,token_expires_at,last_refreshed_at,created_at,updated_at",
    )
    print("Supabase connected_accounts rows:")
    print(json.dumps(db_accounts, indent=2))

    validate_persistence(api_accounts=api_accounts, db_accounts=db_accounts, tenant_id=tenant_id, client_id=client_id)
    print("connected_accounts persistence check completed successfully.")
    return 0


def validate_persistence(
    *,
    api_accounts: dict,
    db_accounts: list[dict],
    tenant_id: str,
    client_id: str,
) -> None:
    api_google = [
        item
        for item in api_accounts.get("accounts", [])
        if item.get("platform") == "google_ads"
    ]
    if not api_google:
        raise RuntimeError(
            "No google_ads accounts were returned by the API. Run tests/test_google_callback_exchange.py first."
        )
    if not db_accounts:
        raise RuntimeError(
            "No connected_accounts rows were returned by Supabase. Run tests/test_google_callback_exchange.py first."
        )

    api_by_id = {str(item["id"]): item for item in api_google}
    db_by_id = {str(item["id"]): item for item in db_accounts}

    missing_in_db = sorted(set(api_by_id) - set(db_by_id))
    if missing_in_db:
        raise RuntimeError(f"Connected accounts visible in API but missing in Supabase: {missing_in_db}")

    for account_id, api_item in api_by_id.items():
        db_item = db_by_id[account_id]
        if str(db_item.get("tenant_id")) != tenant_id:
            raise RuntimeError(f"DB tenant_id mismatch for {account_id}: {db_item.get('tenant_id')} != {tenant_id}")
        if str(db_item.get("client_id")) != client_id:
            raise RuntimeError(f"DB client_id mismatch for {account_id}: {db_item.get('client_id')} != {client_id}")
        if db_item.get("platform") != "google_ads":
            raise RuntimeError(f"DB platform mismatch for {account_id}: {db_item.get('platform')}")
        if db_item.get("platform_account_id") != api_item.get("platform_account_id"):
            raise RuntimeError(
                f"platform_account_id mismatch for {account_id}: "
                f"{db_item.get('platform_account_id')} != {api_item.get('platform_account_id')}"
            )
        if db_item.get("status") != api_item.get("status"):
            raise RuntimeError(f"status mismatch for {account_id}: {db_item.get('status')} != {api_item.get('status')}")
        if not db_item.get("last_refreshed_at"):
            raise RuntimeError(f"Expected last_refreshed_at to be populated for {account_id}.")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"connected_accounts persistence check failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
