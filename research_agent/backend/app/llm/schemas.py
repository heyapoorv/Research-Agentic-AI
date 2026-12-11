"""
LLM abstraction schemas.

All types that cross the LLMProvider boundary are defined here.
No provider-specific types leak outside this package.
"""
from __future__ import annotations

import enum
import time
from typing import Any, AsyncIterator, Iterator, Type

from pydantic import BaseModel, Field


# ── Message types ────────────────────────────────────────────────────────────

class MessageRole(str, enum.Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class LLMMessage(BaseModel):
    role: MessageRole
    content: str
    name: str | None = None          # for tool messages


class LLMRequest(BaseModel):
    """Fully describes a single LLM call.  Provider-agnostic."""

    messages: list[LLMMessage]
    temperature: float = 0.2
    max_tokens: int | None = None
    top_p: float | None = None
    stop_sequences: list[str] | None = None
    # When set, instructs the provider to return valid JSON
    json_mode: bool = False
    # Arbitrary extra kwargs forwarded as-is to the underlying SDK
    extra: dict[str, Any] = Field(default_factory=dict)


# ── Response types ────────────────────────────────────────────────────────────

class TokenUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class LLMResponse(BaseModel):
    """Normalised response from any LLM provider."""

    content: str
    model: str
    provider: str
    token_usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0
    finish_reason: str | None = None
    # Raw provider response stored for debugging / LangSmith tracing
    raw: dict[str, Any] | None = None


class StreamChunk(BaseModel):
    """A single token/chunk from a streaming response."""
    delta: str
    finish_reason: str | None = None


# ── Model metadata ────────────────────────────────────────────────────────────

class ModelMetadata(BaseModel):
    name: str
    provider: str
    max_context_tokens: int
    supports_structured_output: bool = False
    supports_streaming: bool = True
    supports_tool_calling: bool = False
    cost_per_1k_prompt_tokens: float | None = None
    cost_per_1k_completion_tokens: float | None = None


# ── Error hierarchy ───────────────────────────────────────────────────────────

class LLMError(Exception):
    """Base class for all normalised LLM errors."""

    def __init__(self, message: str, provider: str, original: Exception | None = None):
        super().__init__(message)
        self.provider = provider
        self.original = original


class LLMRateLimitError(LLMError):
    """Provider is rate-limiting the request — safe to retry with backoff."""


class LLMContextLengthError(LLMError):
    """Input exceeds the model's context window — do NOT retry as-is."""


class LLMAuthError(LLMError):
    """Invalid or missing API key — do NOT retry."""


class LLMTimeoutError(LLMError):
    """Request timed out — may be retried."""


class LLMProviderError(LLMError):
    """Generic provider-side error."""


# ── Helper: timing context ────────────────────────────────────────────────────

class LatencyTimer:
    """Context manager that measures wall-clock milliseconds."""

    def __enter__(self) -> "LatencyTimer":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *_) -> None:
        self.elapsed_ms = (time.perf_counter() - self._start) * 1000

    @property
    def ms(self) -> float:
        return getattr(self, "elapsed_ms", 0.0)
