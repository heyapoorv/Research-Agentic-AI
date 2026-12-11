"""
Health and readiness endpoints.

These are intentionally kept outside /api/v1 so load balancers
and container orchestrators can probe them without auth headers.

GET /health — liveness probe: process is running
GET /ready  — readiness probe: all dependencies reachable
GET /api/v1/system/status — human-readable config status (no secrets exposed)
"""
from __future__ import annotations

import structlog
from fastapi import APIRouter

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Liveness probe")
async def health() -> dict:
    """Returns 200 OK when the application process is running."""
    return {"status": "ok"}


@router.get("/ready", summary="Readiness probe")
async def readiness() -> dict:
    """
    Returns 200 OK when all required dependencies are reachable.
    Returns 503 if any required dependency is down.
    """
    from fastapi import status
    from fastapi.responses import JSONResponse
    from app.core.config import settings

    checks: dict[str, str] = {}
    all_ok = True

    # ── PostgreSQL ──────────────────────────────────────────────────────────
    try:
        from app.core.database import get_engine
        from sqlalchemy import text
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["postgresql"] = "ok"
    except Exception as exc:
        logger.warning("readiness_postgresql_failed", error=str(exc))
        checks["postgresql"] = "unavailable"
        all_ok = False

    # ── Redis ───────────────────────────────────────────────────────────────
    try:
        import redis.asyncio as aioredis
        r = aioredis.from_url(settings.redis_url, socket_connect_timeout=2)
        await r.ping()
        await r.aclose()
        checks["redis"] = "ok"
    except Exception as exc:
        logger.warning("readiness_redis_failed", error=str(exc))
        checks["redis"] = "unavailable"
        all_ok = False

    # ── Qdrant ──────────────────────────────────────────────────────────────
    try:
        import httpx
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.qdrant_url}/healthz")
            resp.raise_for_status()
        checks["qdrant"] = "ok"
    except Exception as exc:
        logger.warning("readiness_qdrant_failed", error=str(exc))
        checks["qdrant"] = "unavailable"
        all_ok = False

    # ── MinIO / S3 ──────────────────────────────────────────────────────────
    try:
        import httpx
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.s3_endpoint}/minio/health/live")
        checks["minio"] = "ok" if resp.status_code in (200, 403) else "unavailable"
    except Exception as exc:
        logger.warning("readiness_minio_failed", error=str(exc))
        checks["minio"] = "unavailable"
        # MinIO is not strictly required for API startup — warn only
        # all_ok = False

    payload = {"status": "ready" if all_ok else "degraded", "checks": checks}
    status_code = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(content=payload, status_code=status_code)
