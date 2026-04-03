from __future__ import annotations

import asyncio
import importlib
import json
import os
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from storage3 import SyncStorageClient
from supabase import Client, create_client


BACKEND_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = BACKEND_ROOT / ".env"
DEFAULT_API_BASE_URL = "http://localhost:8000"
DEFAULT_API_V1_PREFIX = "/api/v1"
DEFAULT_BUCKET = "copilot-workspaces"
EXPECTED_APP_NAME = "Omnichannel SaaS Backend"
TEST_CLIENT_KEY = "e2e-simulate-google"

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def main() -> int:
    load_env_file(ENV_PATH)

    supabase_url = require_env("SUPABASE_URL")
    supabase_anon_key = require_env("SUPABASE_ANON_KEY")
    test_email = require_env("TEST_EMAIL")
    test_password = require_env("TEST_PASSWORD")
    bucket_name = os.getenv("SUPABASE_WORKSPACE_BUCKET", DEFAULT_BUCKET)
    api_base_url = os.getenv("API_BASE_URL", DEFAULT_API_BASE_URL).rstrip("/")
    api_v1_prefix = normalize_api_prefix(os.getenv("API_V1_PREFIX", DEFAULT_API_V1_PREFIX))

    supabase = build_client(supabase_url, supabase_anon_key)
    auth_response = supabase.auth.sign_in_with_password(
        {
            "email": test_email,
            "password": test_password,
        }
    )

    # The API request must use the short-lived access token returned by password auth.
    access_token, user_id = extract_session(auth_response)
    print(f"Authenticated Supabase user: {user_id}")

    tenant_id = ensure_tenant(supabase=supabase, user_id=user_id)
    client_id = ensure_client(supabase=supabase, tenant_id=tenant_id)
    print(f"Using tenant_id: {tenant_id}")
    print(f"Using client_id: {client_id}")

    payload = build_audit_payload(tenant_id=tenant_id, client_id=client_id)
    response_json = trigger_audit(
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        payload=payload,
    )

    print("API response:")
    print(json.dumps(response_json, indent=2))

    verify_workspace_uploads(
        supabase_url=supabase_url,
        supabase_anon_key=supabase_anon_key,
        access_token=access_token,
        bucket_name=bucket_name,
        tenant_id=tenant_id,
        client_id=client_id,
    )
    print("E2E simulate flow completed successfully.")
    return 0


def load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        os.environ.setdefault(key, value)


def require_env(name: str) -> str:
    value = os.getenv(name)
    if value:
        return value
    raise RuntimeError(f"Missing required environment variable: {name}")


def build_client(url: str, key: str) -> Client:
    return create_client(url.rstrip("/"), key)


def extract_session(auth_response: Any) -> tuple[str, str]:
    session = getattr(auth_response, "session", None)
    user = getattr(auth_response, "user", None)

    if session is None and hasattr(auth_response, "model_dump"):
        dumped = auth_response.model_dump()
        session = dumped.get("session")
        user = dumped.get("user")

    access_token = getattr(session, "access_token", None)
    if access_token is None and isinstance(session, dict):
        access_token = session.get("access_token")

    user_id = getattr(user, "id", None)
    if user_id is None and isinstance(user, dict):
        user_id = user.get("id")

    if not access_token or not user_id:
        raise RuntimeError("Supabase sign-in succeeded but session data was incomplete.")

    return str(access_token), str(user_id)


def ensure_tenant(*, supabase: Client, user_id: str) -> str:
    existing_membership = (
        supabase.table("tenant_memberships")
        .select("tenant_id")
        .eq("user_id", user_id)
        .eq("status", "active")
        .limit(1)
        .execute()
    )
    membership_rows = _ensure_response_data(existing_membership, "tenant membership lookup", allow_empty=True)
    if membership_rows:
        return str(membership_rows[0]["tenant_id"])

    tenant_id = str(uuid4())
    tenant_payload = {
        "id": tenant_id,
        "slug": f"tenant-{tenant_id[:8]}",
        "name": f"E2E Tenant {tenant_id[:8]}",
        "status": "active",
        "created_by": user_id,
        "settings": {"seeded_by": "tests/test_e2e_simulate.py"},
        "workspace_root": f"supabase://{os.getenv('SUPABASE_WORKSPACE_BUCKET', DEFAULT_BUCKET)}/{tenant_id}/",
    }
    supabase.table("tenants").insert(tenant_payload).execute()
    membership_payload = {
        "tenant_id": tenant_id,
        "user_id": user_id,
        "role": "owner",
        "status": "active",
        "is_default": True,
        "invited_by": user_id,
    }
    supabase.table("tenant_memberships").insert(membership_payload).execute()
    return tenant_id


def ensure_client(*, supabase: Client, tenant_id: str) -> str:
    existing_response = (
        supabase.table("clients")
        .select("id,client_key")
        .eq("tenant_id", tenant_id)
        .eq("client_key", TEST_CLIENT_KEY)
        .limit(1)
        .execute()
    )
    existing_data = _ensure_response_data(existing_response, "client lookup", allow_empty=True)
    if existing_data:
        return str(existing_data[0]["id"])

    client_payload = {
        "id": str(uuid4()),
        "tenant_id": tenant_id,
        "client_key": TEST_CLIENT_KEY,
        "name": "E2E Simulate Client",
        "industry": "SaaS",
        "business_type": "saas",
        "lifecycle_stage": "onboarding",
        "active_platforms": ["google"],
        "metadata": {
            "seeded_by": "tests/test_e2e_simulate.py",
            "mode": "simulate",
        },
    }
    insert_response = supabase.table("clients").insert(client_payload).execute()
    insert_data = _ensure_response_data(insert_response, "client insert", allow_empty=True)
    if insert_data:
        return str(insert_data[0]["id"])
    return client_payload["id"]


def build_audit_payload(*, tenant_id: str, client_id: str) -> dict[str, Any]:
    return {
        "tenant_id": tenant_id,
        "client_id": client_id,
        "command": "audit",
        "business_context": {
            "industry": "SaaS",
            "business_type": "saas",
            "monthly_budget": "$5,000",
            "primary_goal": "pipeline growth",
            "geo_scope": "United States",
            "active_platforms": ["google"],
            "notes": "Terminal-driven simulated onboarding audit.",
        },
        "platform_inputs": [
            {
                "platform": "google",
                "exports": {
                    "summary": {
                        "spend": 5000,
                        "clicks": 1200,
                        "impressions": 54000,
                    },
                    "source": "test_e2e_simulate.py",
                },
                "notes": "Seed data for simulate-mode Google audit.",
            }
        ],
        "force_simulation": True,
    }


def trigger_audit(
    *,
    api_base_url: str,
    api_v1_prefix: str,
    access_token: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    url = f"{api_base_url}{api_v1_prefix}/audits/run"
    with httpx.Client(timeout=60.0) as client:
        route_error = detect_route_mismatch(
            client=client,
            api_base_url=api_base_url,
            expected_path=f"{api_v1_prefix}/audits/run",
        )
        if route_error is None:
            response = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        else:
            print(
                "Remote FastAPI app does not expose the audit route. "
                "Falling back to the local saas-backend ASGI app."
            )
            print(route_error)
            response = asyncio.run(
                post_against_local_asgi_app(
                    path=f"{api_v1_prefix}/audits/run",
                    access_token=access_token,
                    payload=payload,
                )
            )

    if response.status_code >= 400:
        raise RuntimeError(f"Audit request failed ({response.status_code}): {response.text}")
    return response.json()


def detect_route_mismatch(*, client: httpx.Client, api_base_url: str, expected_path: str) -> str | None:
    openapi_url = f"{api_base_url}/openapi.json"
    response = client.get(openapi_url)
    if response.status_code >= 400:
        return (
            f"FastAPI OpenAPI discovery failed at {openapi_url} ({response.status_code}). "
            "Confirm the backend is running on the expected host/port."
        )

    document = response.json()
    app_title = str(document.get("info", {}).get("title", "")).strip()
    paths = document.get("paths", {})
    if app_title and app_title != EXPECTED_APP_NAME:
        return (
            f"Expected FastAPI app title {EXPECTED_APP_NAME!r}, but found {app_title!r} "
            f"at {api_base_url}. Falling back to the local saas-backend ASGI app."
        )
    if expected_path not in paths:
        available_paths = ", ".join(sorted(paths.keys()))
        return (
            f"Expected route {expected_path} is not registered on the running FastAPI app. "
            f"Available paths: {available_paths}"
        )
    return None


async def post_against_local_asgi_app(
    *,
    path: str,
    access_token: str,
    payload: dict[str, Any],
) -> httpx.Response:
    module = importlib.import_module("app.main")
    app = getattr(module, "app", None)
    if app is None:
        raise RuntimeError("Unable to import FastAPI app from app.main.")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://local-app", timeout=60.0) as client:
        return await client.post(
            path,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json=payload,
        )


def verify_workspace_uploads(
    *,
    supabase_url: str,
    supabase_anon_key: str,
    access_token: str,
    bucket_name: str,
    tenant_id: str,
    client_id: str,
) -> None:
    prefix = f"{tenant_id}/{client_id}/workspace/ads"
    storage = build_storage_client(
        supabase_url=supabase_url,
        api_key=supabase_anon_key,
        access_token=access_token,
    )
    response = storage.from_(bucket_name).list(
        prefix,
        {
            "limit": 100,
            "offset": 0,
            "sortBy": {"column": "name", "order": "asc"},
        },
    )
    object_names = sorted(
        name
        for name in (_extract_storage_name(item) for item in response or [])
        if name is not None
    )
    print(f"Workspace objects under {bucket_name}/{prefix}:")
    print(json.dumps(object_names, indent=2))

    required_files = {"account.md", "intent-map.md"}
    missing = sorted(required_files.difference(object_names))
    if missing:
        raise RuntimeError(f"Workspace verification failed. Missing files: {', '.join(missing)}")


def build_storage_client(*, supabase_url: str, api_key: str, access_token: str) -> SyncStorageClient:
    return SyncStorageClient(
        url=f"{supabase_url.rstrip('/')}/storage/v1/",
        headers={
            "apikey": api_key,
            "Authorization": f"Bearer {access_token}",
        },
    )


def _extract_storage_name(item: Any) -> str | None:
    if hasattr(item, "name"):
        return str(getattr(item, "name"))
    if isinstance(item, dict) and item.get("name"):
        return str(item["name"])
    return None


def _ensure_response_data(response: Any, action: str, allow_empty: bool = False) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if data is None and hasattr(response, "model_dump"):
        dumped = response.model_dump()
        data = dumped.get("data")
    if data is None and isinstance(response, dict):
        data = response.get("data")
    if data is None:
        data = []
    if not isinstance(data, list):
        data = [data]
    if not allow_empty and not data:
        raise RuntimeError(f"Supabase {action} returned no data.")
    return data


def normalize_api_prefix(prefix: str) -> str:
    prefix = prefix.strip() or DEFAULT_API_V1_PREFIX
    if not prefix.startswith("/"):
        prefix = f"/{prefix}"
    return prefix.rstrip("/") or DEFAULT_API_V1_PREFIX


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"E2E simulate test failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
