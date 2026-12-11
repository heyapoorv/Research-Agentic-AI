"""
Shared retry + timeout decorator for all LLM providers.
Uses tenacity for clean exponential backoff with jitter.
"""
from __future__ import annotations

import asyncio
import functools
import logging
from typing import Any, Callable, Type

import structlog
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from app.llm.schemas import LLMError, LLMRateLimitError, LLMTimeoutError

logger = structlog.get_logger(__name__)

# Errors that are safe to retry
_RETRYABLE = (LLMRateLimitError, LLMTimeoutError)

DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_TIMEOUT_SECONDS = 60.0


async def with_retry(
    coro_fn: Callable,
    *args: Any,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    provider_name: str = "unknown",
    **kwargs: Any,
) -> Any:
    """
    Execute an async coroutine with:
    - Configurable timeout per attempt
    - Exponential backoff with jitter on retryable errors
    - Structured log for each retry

    Args:
        coro_fn: The coroutine factory (called with *args, **kwargs per attempt).
        max_attempts: Total attempts before giving up.
        timeout_seconds: Per-attempt wall-clock timeout.
        provider_name: Used in log messages.

    Raises:
        LLMTimeoutError: If the last attempt times out.
        LLMRateLimitError | LLMProviderError: As raised by the final attempt.
    """
    last_exc: Exception | None = None

    async for attempt in AsyncRetrying(
        retry=retry_if_exception_type(_RETRYABLE),
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential_jitter(initial=1, max=30, jitter=2),
        reraise=True,
    ):
        with attempt:
            try:
                return await asyncio.wait_for(
                    coro_fn(*args, **kwargs),
                    timeout=timeout_seconds,
                )
            except asyncio.TimeoutError as exc:
                logger.warning(
                    "llm_timeout",
                    provider=provider_name,
                    attempt=attempt.retry_state.attempt_number,
                    timeout_s=timeout_seconds,
                )
                raise LLMTimeoutError(
                    f"Request timed out after {timeout_seconds}s",
                    provider=provider_name,
                    original=exc,
                ) from exc
