from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.tenant import _enum_values


class ConnectedAccountPlatform(str, enum.Enum):
    GOOGLE_ADS = "google_ads"
    META_ADS = "meta_ads"


class ConnectedAccountStatus(str, enum.Enum):
    ACTIVE = "active"
    DISCONNECTED = "disconnected"
    REAUTH_REQUIRED = "reauth_required"
    ERROR = "error"


class ConnectedAccount(Base):
    __tablename__ = "connected_accounts"
    __table_args__ = (
        UniqueConstraint(
            "client_id",
            "platform",
            "platform_account_id",
            name="uq_connected_accounts_client_platform_account",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    platform: Mapped[ConnectedAccountPlatform] = mapped_column(
        Enum(ConnectedAccountPlatform, name="connected_account_platform", values_callable=_enum_values),
        nullable=False,
    )
    status: Mapped[ConnectedAccountStatus] = mapped_column(
        Enum(ConnectedAccountStatus, name="connected_account_status", values_callable=_enum_values),
        nullable=False,
        default=ConnectedAccountStatus.ACTIVE,
    )
    platform_account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    platform_account_name: Mapped[str | None] = mapped_column(String(255))
    connection_label: Mapped[str | None] = mapped_column(String(255))
    login_customer_id: Mapped[str | None] = mapped_column(String(64))
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False, default=list)
    access_token_encrypted: Mapped[str | None] = mapped_column(Text)
    refresh_token_encrypted: Mapped[str | None] = mapped_column(Text)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connected_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auth.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    account_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    tenant: Mapped["Tenant"] = relationship(back_populates="connected_accounts")
    client: Mapped["Client"] = relationship(back_populates="connected_accounts")
