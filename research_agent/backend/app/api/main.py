"""
FastAPI application factory.

Layers applied (order matters):
  1. Middleware: RequestID → StructuredLogging
  2. Exception handlers: AppError → 422 → generic 500
  3. Routers: health + /api/v1/*
"""
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.endpoints.health import router as health_router
from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logger import setup_logging
from app.core.middleware import RequestIDMiddleware, StructuredLoggingMiddleware
from app.schemas.api import ErrorBody, ErrorResponse

# ── Logging setup ─────────────────────────────────────────────────────────
setup_logging(settings.log_level)
logger = structlog.get_logger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        description=(
            "Autonomous Multi-Agent Research & Report Generation Platform. "
            "See /docs for interactive API reference."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # ── Middleware (applied in reverse order — last added = outermost) ────
    app.add_middleware(StructuredLoggingMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    # ── Exception Handlers ────────────────────────────────────────────────
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.warning(
            "app_error",
            error_code=exc.error_code,
            detail=exc.detail,
            path=request.url.path,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error=ErrorBody(
                    code=exc.error_code,
                    message=exc.detail,
                    request_id=request_id,
                )
            ).model_dump(),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.warning("validation_error", errors=exc.errors(), path=request.url.path)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=ErrorResponse(
                error=ErrorBody(
                    code="validation_error",
                    message="Request validation failed.",
                    request_id=request_id,
                    details={"errors": exc.errors()},
                )
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.error(
            "unhandled_exception",
            exc_type=type(exc).__name__,
            exc_message=str(exc),
            path=request.url.path,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                error=ErrorBody(
                    code="internal_error",
                    message="An unexpected internal error occurred.",
                    request_id=request_id,
                )
            ).model_dump(),
        )

    # ── Routers ───────────────────────────────────────────────────────────
    app.include_router(health_router)        # /health, /ready
    app.include_router(api_v1_router)        # /api/v1/*

    @app.on_event("startup")
    async def on_startup() -> None:
        logger.info(
            "application_started",
            environment=settings.environment,
            version="0.1.0",
        )

    @app.on_event("shutdown")
    async def on_shutdown() -> None:
        logger.info("application_shutdown")

    return app


app = create_app()
