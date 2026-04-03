from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


PlatformName = Literal["google", "meta", "linkedin", "tiktok", "microsoft", "youtube", "apple"]
AuditCommandName = Literal[
    "audit",
    "plan",
    "google",
    "meta",
    "linkedin",
    "tiktok",
    "microsoft",
    "youtube",
    "landing",
    "budget",
    "creative",
    "competitor",
]


class BusinessContext(BaseModel):
    industry: str | None = None
    business_type: str | None = None
    monthly_budget: str | None = None
    primary_goal: str | None = None
    geo_scope: str | None = None
    active_platforms: list[PlatformName] = Field(default_factory=list)
    notes: str | None = None


class PlatformInput(BaseModel):
    platform: PlatformName
    credentials: dict[str, str] = Field(default_factory=dict)
    exports: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None


class AuditRunRequest(BaseModel):
    tenant_id: UUID
    client_id: UUID
    command: AuditCommandName = "audit"
    business_context: BusinessContext = Field(default_factory=BusinessContext)
    platform_inputs: list[PlatformInput] = Field(default_factory=list)
    force_simulation: bool = False

    def redacted_payload(self) -> dict[str, Any]:
        payload = self.model_dump(mode="json")
        for item in payload["platform_inputs"]:
            item["credentials"] = {key: "***" for key in item.get("credentials", {})}
        return payload

    def platform_names(self) -> list[str]:
        names = {item.platform for item in self.platform_inputs}
        names.update(self.business_context.active_platforms)
        return sorted(names)


class OutputArtifact(BaseModel):
    name: str
    path: str


class AuditRunResponse(BaseModel):
    audit_run_id: UUID
    tenant_id: UUID
    client_id: UUID
    command: AuditCommandName
    status: str
    artifacts_uri: str | None
    workspace_uri: str | None
    aggregate_health_score: float | None
    summary: str | None
    output_files: list[OutputArtifact]
