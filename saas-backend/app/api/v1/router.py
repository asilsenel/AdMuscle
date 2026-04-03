from fastapi import APIRouter

from app.api.v1.routes import audits, health


api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(audits.router, prefix="/audits", tags=["audits"])
