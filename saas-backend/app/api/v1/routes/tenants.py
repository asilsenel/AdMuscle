from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedAgencyUser, get_current_user, get_db, list_accessible_tenants
from app.db.session import SessionLocal
from app.models.tenant import Tenant, TenantStatus
from app.models.tenant_membership import TenantMembership, TenantMembershipRole, TenantMembershipStatus
from app.schemas.tenant import TenantCreateRequest, TenantListResponse, TenantMembershipSummary, TenantSummary


router = APIRouter()
SLUG_SANITIZER = re.compile(r"[^a-z0-9]+")


@router.get("", response_model=TenantListResponse)
def list_tenants(
    db: Session = Depends(get_db),
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
) -> TenantListResponse:
    memberships = list_accessible_tenants(db=db, current_user=current_user)
    return TenantListResponse(tenants=[_serialize_membership(item) for item in memberships])


@router.post("", response_model=TenantMembershipSummary, status_code=status.HTTP_201_CREATED)
def create_tenant(
    request: TenantCreateRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
) -> TenantMembershipSummary:
    existing_memberships = list_accessible_tenants(db=db, current_user=current_user)
    with SessionLocal() as write_db:
        tenant = Tenant(
            id=uuid.uuid4(),
            slug=request.slug or _slugify(request.name),
            name=request.name.strip(),
            status=TenantStatus.ACTIVE,
            created_by=current_user.user_id,
        )
        membership = TenantMembership(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            user_id=current_user.user_id,
            role=TenantMembershipRole.OWNER,
            status=TenantMembershipStatus.ACTIVE,
            is_default=not existing_memberships,
            invited_by=current_user.user_id,
        )
        write_db.add(tenant)
        write_db.add(membership)
        try:
            write_db.commit()
        except IntegrityError as exc:
            write_db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Tenant slug already exists. Choose a different slug.",
            ) from exc

        write_db.refresh(membership)
        write_db.refresh(tenant)
        membership.tenant = tenant
        return _serialize_membership(membership)


def _serialize_membership(membership: TenantMembership) -> TenantMembershipSummary:
    tenant = membership.tenant
    if tenant is None:
        raise HTTPException(status_code=500, detail="Tenant membership is missing tenant data.")
    return TenantMembershipSummary(
        tenant=TenantSummary(
            id=tenant.id,
            slug=tenant.slug,
            name=tenant.name,
            status=tenant.status.value,
            created_at=tenant.created_at,
            updated_at=tenant.updated_at,
        ),
        role=membership.role.value,
        status=membership.status.value,
        is_default=membership.is_default,
    )


def _slugify(value: str) -> str:
    base = SLUG_SANITIZER.sub("-", value.strip().lower()).strip("-")
    base = base or "tenant"
    return f"{base}-{uuid.uuid4().hex[:6]}"
