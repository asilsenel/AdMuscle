from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    TENANT_WRITE_ROLES,
    AuthenticatedAgencyUser,
    get_current_user,
    get_db,
    require_tenant_access,
)
from app.db.session import SessionLocal
from app.models.client import Client
from app.schemas.client import ClientCreateRequest, ClientListResponse, ClientResponse


router = APIRouter()
KEY_SANITIZER = re.compile(r"[^a-z0-9]+")


@router.get("/{tenant_id}/clients", response_model=ClientListResponse)
def list_clients(
    tenant_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
) -> ClientListResponse:
    require_tenant_access(db=db, current_user=current_user, tenant_id=tenant_id)
    stmt = select(Client).where(Client.tenant_id == tenant_id).order_by(Client.name.asc())
    clients = list(db.scalars(stmt))
    return ClientListResponse(clients=[_serialize_client(item) for item in clients])


@router.post("/{tenant_id}/clients", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
def create_client(
    tenant_id: uuid.UUID,
    request: ClientCreateRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
) -> ClientResponse:
    require_tenant_access(
        db=db,
        current_user=current_user,
        tenant_id=tenant_id,
        allowed_roles=TENANT_WRITE_ROLES,
    )
    with SessionLocal() as write_db:
        client = Client(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            client_key=request.client_key or _client_key(request.name),
            name=request.name.strip(),
            industry=request.industry,
            business_type=request.business_type,
            lifecycle_stage=request.lifecycle_stage,
            active_platforms=request.active_platforms,
            client_metadata=request.metadata,
        )
        write_db.add(client)
        try:
            write_db.commit()
        except IntegrityError as exc:
            write_db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Client key already exists for this tenant.",
            ) from exc

        write_db.refresh(client)
        return _serialize_client(client)


def _serialize_client(client: Client) -> ClientResponse:
    return ClientResponse(
        id=client.id,
        tenant_id=client.tenant_id,
        client_key=client.client_key,
        name=client.name,
        industry=client.industry,
        business_type=client.business_type,
        lifecycle_stage=client.lifecycle_stage,
        active_platforms=client.active_platforms,
        metadata=client.client_metadata,
        created_at=client.created_at,
        updated_at=client.updated_at,
    )


def _client_key(value: str) -> str:
    base = KEY_SANITIZER.sub("-", value.strip().lower()).strip("-")
    base = base or "client"
    return f"{base}-{uuid.uuid4().hex[:6]}"
