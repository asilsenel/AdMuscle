from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    app_name: str = "Omnichannel SaaS Backend"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/omnichannel_saas"
    supabase_url: str
    supabase_anon_key: str | None = None
    supabase_service_role_key: str
    supabase_jwt_secret: str
    supabase_workspace_bucket: str = "copilot-workspaces"
    token_encryption_key: str | None = None
    oauth_state_secret: str | None = None
    frontend_base_url: str | None = None
    google_ads_client_id: str | None = None
    google_ads_client_secret: str | None = None
    google_ads_developer_token: str | None = None
    google_ads_redirect_uri: str | None = None
    meta_app_id: str | None = None
    meta_app_secret: str | None = None
    meta_redirect_uri: str | None = None
    claude_bin: str = "claude"
    claude_ads_repo: Path = WORKSPACE_ROOT / "claude-ads-main"
    google_ads_copilot_repo: Path = WORKSPACE_ROOT / "google-ads-copilot-main"
    claude_ads_runtime_mode: Literal["simulate", "installed", "repo_sync"] = "simulate"
    claude_max_budget_usd: float = 8.0
    artifacts_root: Path = BACKEND_ROOT / "var" / "artifacts"

    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def workspace_template_dir(self) -> Path:
        return self.google_ads_copilot_repo / "workspace-template" / "ads"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as exc:
        missing_env_vars = sorted(
            {
                str(error["loc"][0]).upper()
                for error in exc.errors()
                if error.get("type") == "missing" and error.get("loc")
            }
        )
        if missing_env_vars:
            joined = ", ".join(missing_env_vars)
            raise RuntimeError(
                "Backend startup failed. Add the missing environment variable(s) to .env: "
                f"{joined}"
            ) from exc
        raise
