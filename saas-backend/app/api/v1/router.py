from fastapi import APIRouter

from app.api.v1.routes import accounts, audits, clients, health, tenants


api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(tenants.router, prefix="/tenants", tags=["tenants"])
api_router.include_router(clients.router, prefix="/tenants", tags=["clients"])
api_router.include_router(accounts.router, tags=["accounts"])
api_router.include_router(audits.router, prefix="/audits", tags=["audits"])
