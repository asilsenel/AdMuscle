from __future__ import annotations

import asyncio
import importlib
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
from supabase import Client, create_client


BACKEND_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = BACKEND_ROOT / ".env"
DEFAULT_API_BASE_URL = "http://localhost:8000"
DEFAULT_API_V1_PREFIX = "/api/v1"
EXPECTED_APP_NAME = "Omnichannel SaaS Backend"
SMOKE_TENANT_NAME = "Google Connect Smoke Tenant"
SMOKE_CLIENT_NAME = "Google Connect Smoke Client"
SMOKE_CLIENT_KEY = "google-connect-smoke"

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def main() -> int:
    load_env_file(ENV_PATH)

    supabase_url = require_env("SUPABASE_URL")
    supabase_anon_key = require_env("SUPABASE_ANON_KEY")
    test_email = require_env("TEST_EMAIL")
    test_password = require_env("TEST_PASSWORD")
    frontend_base_url = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000").rstrip("/")
    api_base_url = os.getenv("API_BASE_URL", DEFAULT_API_BASE_URL).rstrip("/")
    api_v1_prefix = normalize_api_prefix(os.getenv("API_V1_PREFIX", DEFAULT_API_V1_PREFIX))

    supabase = build_client(supabase_url, supabase_anon_key)
    auth_response = supabase.auth.sign_in_with_password({"email": test_email, "password": test_password})
    access_token, user_id = extract_session(auth_response)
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

    connect_payload = request_api(
        method="POST",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants/{tenant_id}/clients/{client_id}/accounts/google/connect",
        json_body={"redirect_uri": f"{frontend_base_url}/integrations/google/callback"},
    )
    print("POST /accounts/google/connect response:")
    print(json.dumps(connect_payload, indent=2))

    validate_connect_response(connect_payload, tenant_id=tenant_id, client_id=client_id)
    print("Google connect smoke test completed successfully.")
    return 0


def load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'").strip('"'))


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


def resolve_tenant_id(
    *,
    api_base_url: str,
    api_v1_prefix: str,
    access_token: str,
    tenants_payload: dict[str, Any],
) -> str:
    tenants = tenants_payload.get("tenants", [])
    if tenants:
        default = next((item for item in tenants if item.get("is_default")), tenants[0])
        tenant = default.get("tenant", {})
        tenant_id = tenant.get("id")
        if tenant_id:
            return str(tenant_id)

    created = request_api(
        method="POST",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants",
        json_body={"name": SMOKE_TENANT_NAME},
    )
    tenant = created.get("tenant", {})
    tenant_id = tenant.get("id")
    if not tenant_id:
        raise RuntimeError("Tenant create response did not include an id.")
    return str(tenant_id)


def resolve_client_id(
    *,
    api_base_url: str,
    api_v1_prefix: str,
    access_token: str,
    tenant_id: str,
) -> str:
    clients_payload = request_api(
        method="GET",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants/{tenant_id}/clients",
    )
    print("GET /tenants/{tenant_id}/clients response:")
    print(json.dumps(clients_payload, indent=2))

    clients = clients_payload.get("clients", [])
    existing = next((item for item in clients if item.get("client_key") == SMOKE_CLIENT_KEY), None)
    if existing:
        return str(existing["id"])

    created = request_api(
        method="POST",
        api_base_url=api_base_url,
        api_v1_prefix=api_v1_prefix,
        access_token=access_token,
        path=f"{api_v1_prefix}/tenants/{tenant_id}/clients",
        json_body={
            "client_key": SMOKE_CLIENT_KEY,
            "name": SMOKE_CLIENT_NAME,
            "business_type": "saas",
            "industry": "SaaS",
            "active_platforms": ["google"],
            "metadata": {"seeded_by": "tests/test_google_connect.py"},
        },
    )
    client_id = created.get("id")
    if not client_id:
        raise RuntimeError("Client create response did not include an id.")
    return str(client_id)


def request_api(
    *,
    method: str,
    api_base_url: str,
    api_v1_prefix: str,
    access_token: str,
    path: str,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    force_local_asgi = os.getenv("FORCE_LOCAL_ASGI", "").strip().lower() in {"1", "true", "yes", "on"}
    route_error = (
        "FORCE_LOCAL_ASGI was enabled."
        if force_local_asgi
        else detect_backend_mismatch(
            api_base_url=api_base_url,
            expected_prefix=api_v1_prefix,
            expected_paths=[
                f"{api_v1_prefix}/tenants",
                f"{api_v1_prefix}/tenants/{{tenant_id}}/clients/{{client_id}}/accounts/{{provider}}/connect",
            ],
        )
    )

    if route_error is None:
        with httpx.Client(timeout=60.0) as client:
            response = client.request(
                method,
                f"{api_base_url}{path}",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
                json=json_body,
            )
    else:
        print("Remote FastAPI app mismatch detected. Falling back to the local saas-backend ASGI app.")
        print(route_error)
        response = asyncio.run(
            request_against_local_asgi_app(
                method=method,
                path=path,
                access_token=access_token,
                json_body=json_body,
            )
        )

    if response.status_code >= 400:
        raise RuntimeError(f"API request failed ({response.status_code}) for {path}: {response.text}")
    return response.json()


def detect_backend_mismatch(*, api_base_url: str, expected_prefix: str, expected_paths: list[str]) -> str | None:
    openapi_url = f"{api_base_url}/openapi.json"
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(openapi_url)
    except httpx.HTTPError as exc:
        return f"OpenAPI discovery failed at {openapi_url}: {exc}"
    if response.status_code >= 400:
        return f"OpenAPI discovery failed at {openapi_url} ({response.status_code})."

    document = response.json()
    title = str(document.get("info", {}).get("title", "")).strip()
    paths = document.get("paths", {})
    if title and title != EXPECTED_APP_NAME:
        return f"Expected app title {EXPECTED_APP_NAME!r}, found {title!r}."
    missing = [path for path in expected_paths if path not in paths]
    if missing:
        available = ", ".join(sorted(paths.keys()))
        return f"Expected paths missing: {', '.join(missing)}. Available: {available}"
    if not any(path.startswith(expected_prefix) for path in paths):
        return f"Expected API prefix {expected_prefix!r} not present."
    return None


async def request_against_local_asgi_app(
    *,
    method: str,
    path: str,
    access_token: str,
    json_body: dict[str, Any] | None,
) -> httpx.Response:
    module = importlib.import_module("app.main")
    app = getattr(module, "app", None)
    if app is None:
        raise RuntimeError("Unable to import FastAPI app from app.main.")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://local-app", timeout=60.0) as client:
        return await client.request(
            method,
            path,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json=json_body,
        )


def validate_connect_response(payload: dict[str, Any], *, tenant_id: str, client_id: str) -> None:
    if payload.get("provider") != "google":
        raise RuntimeError(f"Expected provider 'google', got {payload.get('provider')!r}")
    if str(payload.get("tenant_id")) != tenant_id:
        raise RuntimeError(f"tenant_id mismatch: expected {tenant_id}, got {payload.get('tenant_id')}")
    if str(payload.get("client_id")) != client_id:
        raise RuntimeError(f"client_id mismatch: expected {client_id}, got {payload.get('client_id')}")

    auth_url = payload.get("authorization_url")
    if not auth_url:
        raise RuntimeError("Connect response did not include authorization_url.")

    parsed = urlparse(auth_url)
    params = parse_qs(parsed.query)
    print("Parsed Google authorization URL:")
    print(
        json.dumps(
            {
                "scheme": parsed.scheme,
                "netloc": parsed.netloc,
                "path": parsed.path,
                "query_keys": sorted(params.keys()),
                "redirect_uri": params.get("redirect_uri", [None])[0],
                "state_present": bool(params.get("state")),
                "scope_present": bool(params.get("scope")),
            },
            indent=2,
        )
    )

    if parsed.netloc != "accounts.google.com":
        raise RuntimeError(f"Expected Google OAuth host, got {parsed.netloc!r}")
    if not params.get("state"):
        raise RuntimeError("Google authorization URL is missing state.")
    if not params.get("redirect_uri"):
        raise RuntimeError("Google authorization URL is missing redirect_uri.")
    if not params.get("scope"):
        raise RuntimeError("Google authorization URL is missing scope.")


def normalize_api_prefix(prefix: str) -> str:
    prefix = prefix.strip() or DEFAULT_API_V1_PREFIX
    if not prefix.startswith("/"):
        prefix = f"/{prefix}"
    return prefix.rstrip("/") or DEFAULT_API_V1_PREFIX


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Google connect smoke test failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
