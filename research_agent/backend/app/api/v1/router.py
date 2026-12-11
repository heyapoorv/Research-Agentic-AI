"""
v1 API router — aggregates all v1 endpoint routers.
"""
from fastapi import APIRouter

from app.api.v1.endpoints.research import router as research_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.metrics import router as metrics_router
from app.api.v1.endpoints.system import router as system_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(research_router)
api_v1_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_v1_router.include_router(metrics_router, prefix="/metrics", tags=["metrics"])
api_v1_router.include_router(system_router)
