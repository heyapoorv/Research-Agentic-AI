"""
Standard API error response shape.
All errors returned by the API have this format:

{
  "error": {
    "code":       "not_found",
    "message":    "The requested resource was not found.",
    "request_id": "...",
    "details":    {}        // optional, validation errors etc.
  }
}
"""
from typing import Any

from pydantic import BaseModel


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str | None = None
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class PaginatedMeta(BaseModel):
    total: int
    limit: int
    offset: int


class PaginatedResponse(BaseModel):
    """Generic wrapper used for list endpoints."""
    meta: PaginatedMeta
    items: list[Any]
