from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from storage3 import SyncStorageClient

from app.core.config import Settings


@dataclass(frozen=True)
class RunDirectories:
    run_root: Path
    inputs_dir: Path
    outputs_dir: Path


@dataclass(frozen=True)
class RemoteStorageObject:
    bucket: str
    path: str
    uri: str


class StorageService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.settings.artifacts_root.mkdir(parents=True, exist_ok=True)
        self.storage = SyncStorageClient(
            url=f"{self.settings.supabase_url.rstrip('/')}/storage/v1/",
            headers={
                "apikey": self.settings.supabase_service_role_key,
                "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
            },
        )
        self._ensure_workspace_bucket()

    def prepare_run_directories(
        self,
        *,
        tenant_id: UUID,
        client_id: UUID,
        audit_run_id: UUID,
    ) -> RunDirectories:
        run_root = self.settings.artifacts_root / str(tenant_id) / str(client_id) / str(audit_run_id)
        inputs_dir = run_root / "inputs"
        outputs_dir = run_root / "outputs"
        inputs_dir.mkdir(parents=True, exist_ok=True)
        outputs_dir.mkdir(parents=True, exist_ok=True)
        return RunDirectories(run_root=run_root, inputs_dir=inputs_dir, outputs_dir=outputs_dir)

    def workspace_ads_prefix(self, *, tenant_id: UUID, client_id: UUID) -> str:
        return f"{tenant_id}/{client_id}/workspace/ads"

    def workspace_ads_uri(self, *, tenant_id: UUID, client_id: UUID) -> str:
        prefix = self.workspace_ads_prefix(tenant_id=tenant_id, client_id=client_id)
        return f"supabase://{self.settings.supabase_workspace_bucket}/{prefix}/"

    def list_workspace_root_files(self, *, tenant_id: UUID, client_id: UUID) -> set[str]:
        prefix = self.workspace_ads_prefix(tenant_id=tenant_id, client_id=client_id)
        response = self.storage.from_(self.settings.supabase_workspace_bucket).list(
            prefix,
            {
                "limit": 100,
                "offset": 0,
                "sortBy": {"column": "name", "order": "asc"},
            },
        )
        file_names: set[str] = set()
        for item in response or []:
            name = self._extract_storage_name(item)
            if name:
                file_names.add(name)
        return file_names

    def upload_workspace_markdown(
        self,
        *,
        tenant_id: UUID,
        client_id: UUID,
        file_name: str,
        body: str,
        upsert: bool = True,
    ) -> RemoteStorageObject:
        object_path = f"{self.workspace_ads_prefix(tenant_id=tenant_id, client_id=client_id)}/{file_name}"
        payload = (body.strip() + "\n").encode("utf-8")
        self.storage.from_(self.settings.supabase_workspace_bucket).upload(
            object_path,
            payload,
            {
                "cache-control": "3600",
                "content-type": "text/markdown; charset=utf-8",
                "upsert": str(upsert).lower(),
            },
        )
        return RemoteStorageObject(
            bucket=self.settings.supabase_workspace_bucket,
            path=object_path,
            uri=f"supabase://{self.settings.supabase_workspace_bucket}/{object_path}",
        )

    def write_json(self, path: Path, payload: dict) -> None:
        path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    def write_text(self, path: Path, body: str) -> None:
        path.write_text(body.strip() + "\n", encoding="utf-8")

    def _ensure_workspace_bucket(self) -> None:
        try:
            self.storage.get_bucket(self.settings.supabase_workspace_bucket)
        except Exception:
            self.storage.create_bucket(
                self.settings.supabase_workspace_bucket,
                options={
                    "public": False,
                    "allowed_mime_types": ["text/markdown", "text/plain"],
                    "file_size_limit": 1048576,
                },
            )

    @staticmethod
    def _extract_storage_name(item: object) -> str | None:
        if hasattr(item, "name"):
            return getattr(item, "name")
        if isinstance(item, dict):
            value = item.get("name")
            return str(value) if value else None
        return None
