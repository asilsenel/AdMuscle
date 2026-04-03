from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ClientCreateRequest(BaseModel):
    client_key: str | None = Field(default=None, min_length=2, max_length=100)
    name: str = Field(min_length=2, max_length=255)
    industry: str | None = Field(default=None, max_length=120)
    business_type: str | None = Field(default=None, max_length=120)
    lifecycle_stage: str | None = Field(default=None, max_length=120)
    active_platforms: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ClientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    client_key: str
    name: str
    industry: str | None
    business_type: str | None
    lifecycle_stage: str | None
    active_platforms: list[str]
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ClientListResponse(BaseModel):
    clients: list[ClientResponse]
