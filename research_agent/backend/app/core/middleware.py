"""
Middleware stack:
1. RequestIDMiddleware  — injects X-Request-ID into every request/response.
2. StructuredLoggingMiddleware — logs each request with timing in JSON.
"""
import time
import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = structlog.get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Attaches a unique request ID to every request.
    Priority: use the incoming X-Request-ID header if present, otherwise generate one.
    The ID is propagated back in the response header and bound to the log context.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
        # Bind to structlog context so all logs within this request carry the ID
        structlog.contextvars.bind_contextvars(request_id=request_id)
        request.state.request_id = request_id

        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request_id
        structlog.contextvars.clear_contextvars()
        return response


class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    """
    Logs every HTTP request with: method, path, status code, and duration.
    Uses structlog so output is machine-readable JSON in production.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        log = logger.bind(
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
            client_host=request.client.host if request.client else "unknown",
        )

        if response.status_code >= 500:
            log.error("request_error")
        elif response.status_code >= 400:
            log.warning("request_warning")
        else:
            log.info("request_ok")

        return response
