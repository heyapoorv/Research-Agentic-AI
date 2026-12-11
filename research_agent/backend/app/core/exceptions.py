"""
Domain exceptions and their HTTP mappings.
All business errors must raise one of these; route handlers never catch raw exceptions.
"""
from typing import Any


class AppError(Exception):
    """Base for all application-level errors."""

    status_code: int = 500
    error_code: str = "internal_error"
    detail: str = "An unexpected error occurred."

    def __init__(self, detail: str | None = None, **context: Any) -> None:
        self.detail = detail or self.__class__.detail
        self.context = context
        super().__init__(self.detail)


# ── 404 ────────────────────────────────────────────────────────────────────
class NotFoundError(AppError):
    status_code = 404
    error_code = "not_found"
    detail = "The requested resource was not found."


# ── 400 ────────────────────────────────────────────────────────────────────
class ValidationError(AppError):
    status_code = 400
    error_code = "validation_error"
    detail = "Invalid request data."


class BadRequestError(AppError):
    status_code = 400
    error_code = "bad_request"
    detail = "Bad request."


# ── 409 ────────────────────────────────────────────────────────────────────
class ConflictError(AppError):
    status_code = 409
    error_code = "conflict"
    detail = "Resource already exists or state conflict."


# ── 403 ────────────────────────────────────────────────────────────────────
class ForbiddenError(AppError):
    status_code = 403
    error_code = "forbidden"
    detail = "You do not have permission to perform this action."


# ── 401 ────────────────────────────────────────────────────────────────────
class UnauthorizedError(AppError):
    status_code = 401
    error_code = "unauthorized"
    detail = "Authentication required."


# ── 422 ────────────────────────────────────────────────────────────────────
class StateError(AppError):
    """Raised when an operation is invalid for the current resource state."""
    status_code = 422
    error_code = "invalid_state_transition"
    detail = "This operation is not valid for the current resource state."


# ── 503 ────────────────────────────────────────────────────────────────────
class ServiceUnavailableError(AppError):
    status_code = 503
    error_code = "service_unavailable"
    detail = "A downstream service is currently unavailable."
