"""
OpenAI-compatible provider adapter.

Works for:
  - OpenAI (api.openai.com)
  - Azure OpenAI (set base_url + api_key)
  - Any OpenAI-compatible endpoint (LM Studio, vLLM, etc.)

Never import this directly from agent code.
Use app.llm.factory.get_llm_provider() instead.
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator, Type

import structlog
from pydantic import BaseModel

from app.llm.base import LLMProvider
from app.llm.retry import with_retry
from app.llm.schemas import (
    LatencyTimer,
    LLMAuthError,
    LLMContextLengthError,
    LLMMessage,
    LLMProviderError,
    LLMRateLimitError,
    LLMRequest,
    LLMResponse,
    MessageRole,
    ModelMetadata,
    StreamChunk,
    TokenUsage,
)

logger = structlog.get_logger(__name__)

# Metadata registry for known OpenAI models
_MODEL_REGISTRY: dict[str, ModelMetadata] = {
    "gpt-4o": ModelMetadata(
        name="gpt-4o",
        provider="openai",
        max_context_tokens=128_000,
        supports_structured_output=True,
        supports_streaming=True,
        supports_tool_calling=True,
        cost_per_1k_prompt_tokens=0.005,
        cost_per_1k_completion_tokens=0.015,
    ),
    "gpt-4o-mini": ModelMetadata(
        name="gpt-4o-mini",
        provider="openai",
        max_context_tokens=128_000,
        supports_structured_output=True,
        supports_streaming=True,
        supports_tool_calling=True,
        cost_per_1k_prompt_tokens=0.000150,
        cost_per_1k_completion_tokens=0.000600,
    ),
    "gpt-4-turbo": ModelMetadata(
        name="gpt-4-turbo",
        provider="openai",
        max_context_tokens=128_000,
        supports_structured_output=True,
        supports_streaming=True,
        supports_tool_calling=True,
        cost_per_1k_prompt_tokens=0.010,
        cost_per_1k_completion_tokens=0.030,
    ),
}


class OpenAIProvider(LLMProvider):
    """Adapter for the OpenAI Chat Completions API."""

    provider_name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o",
        base_url: str | None = None,
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
    ) -> None:
        try:
            from openai import AsyncOpenAI
        except ImportError as exc:
            raise ImportError("Install 'openai' to use OpenAIProvider") from exc

        self._model = model
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout_seconds,
            max_retries=0,  # We handle retries ourselves via tenacity
        )

    # ── Internal helpers ─────────────────────────────────────────────────────

    def _to_openai_messages(self, messages: list[LLMMessage]) -> list[dict]:
        return [{"role": m.role.value, "content": m.content} for m in messages]

    def _extract_usage(self, usage: Any) -> TokenUsage:
        if usage is None:
            return TokenUsage()
        return TokenUsage(
            prompt_tokens=getattr(usage, "prompt_tokens", 0),
            completion_tokens=getattr(usage, "completion_tokens", 0),
            total_tokens=getattr(usage, "total_tokens", 0),
        )

    def _normalise_error(self, exc: Exception) -> Exception:
        """Map OpenAI SDK errors to our normalised hierarchy."""
        try:
            from openai import APIConnectionError, AuthenticationError, RateLimitError
            from openai import BadRequestError as OAIBadRequestError
        except ImportError:
            return LLMProviderError(str(exc), provider=self.provider_name, original=exc)

        if isinstance(exc, RateLimitError):
            return LLMRateLimitError(str(exc), provider=self.provider_name, original=exc)
        if isinstance(exc, AuthenticationError):
            return LLMAuthError(str(exc), provider=self.provider_name, original=exc)
        if isinstance(exc, OAIBadRequestError) and "context" in str(exc).lower():
            return LLMContextLengthError(str(exc), provider=self.provider_name, original=exc)
        return LLMProviderError(str(exc), provider=self.provider_name, original=exc)

    async def _raw_generate(self, request: LLMRequest) -> Any:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": self._to_openai_messages(request.messages),
            "temperature": request.temperature,
        }
        if request.max_tokens:
            kwargs["max_tokens"] = request.max_tokens
        if request.top_p is not None:
            kwargs["top_p"] = request.top_p
        if request.stop_sequences:
            kwargs["stop"] = request.stop_sequences
        if request.json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        kwargs.update(request.extra)
        try:
            return await self._client.chat.completions.create(**kwargs)
        except Exception as exc:
            raise self._normalise_error(exc) from exc

    # ── LLMProvider interface ────────────────────────────────────────────────

    async def generate(self, request: LLMRequest) -> LLMResponse:
        with LatencyTimer() as timer:
            resp = await with_retry(
                self._raw_generate,
                request,
                max_attempts=self._max_retries,
                timeout_seconds=self._timeout,
                provider_name=self.provider_name,
            )

        choice = resp.choices[0]
        content = choice.message.content or ""
        usage = self._extract_usage(resp.usage)

        logger.info(
            "llm_generate",
            provider=self.provider_name,
            model=self._model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            latency_ms=round(timer.ms, 2),
        )

        return LLMResponse(
            content=content,
            model=self._model,
            provider=self.provider_name,
            token_usage=usage,
            latency_ms=round(timer.ms, 2),
            finish_reason=choice.finish_reason,
            raw=resp.model_dump() if hasattr(resp, "model_dump") else None,
        )

    async def generate_structured(
        self,
        request: LLMRequest,
        schema: Type[BaseModel],
    ) -> tuple[BaseModel, LLMResponse]:
        json_request = request.model_copy(update={"json_mode": True})
        response = await self.generate(json_request)

        try:
            data = json.loads(response.content)
            parsed = schema.model_validate(data)
            return parsed, response
        except (json.JSONDecodeError, Exception) as exc:
            # Self-correction: ask the model to fix its output
            fix_messages = request.messages + [
                LLMMessage(role=MessageRole.ASSISTANT, content=response.content),
                LLMMessage(
                    role=MessageRole.USER,
                    content=(
                        f"Your response was not valid JSON matching the required schema. "
                        f"Error: {exc}. "
                        f"Schema: {schema.model_json_schema()}. "
                        f"Please respond with ONLY valid JSON."
                    ),
                ),
            ]
            fix_request = request.model_copy(update={"messages": fix_messages, "json_mode": True})
            fix_response = await self.generate(fix_request)
            try:
                data = json.loads(fix_response.content)
                parsed = schema.model_validate(data)
                return parsed, fix_response
            except Exception as final_exc:
                raise LLMProviderError(
                    f"Failed to produce valid structured output after self-correction: {final_exc}",
                    provider=self.provider_name,
                    original=final_exc,
                ) from final_exc

    async def stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": self._to_openai_messages(request.messages),
            "temperature": request.temperature,
            "stream": True,
        }
        if request.max_tokens:
            kwargs["max_tokens"] = request.max_tokens
        kwargs.update(request.extra)

        try:
            async with await self._client.chat.completions.create(**kwargs) as stream:
                async for chunk in stream:
                    delta = chunk.choices[0].delta
                    finish = chunk.choices[0].finish_reason
                    yield StreamChunk(
                        delta=delta.content or "",
                        finish_reason=finish,
                    )
        except Exception as exc:
            raise self._normalise_error(exc) from exc

    async def count_tokens(self, messages: list[LLMMessage]) -> int:
        # Rough approximation: 4 chars ≈ 1 token.
        # Production: use tiktoken if available.
        total_chars = sum(len(m.content) for m in messages)
        return total_chars // 4

    def model_metadata(self) -> ModelMetadata:
        return _MODEL_REGISTRY.get(
            self._model,
            ModelMetadata(
                name=self._model,
                provider=self.provider_name,
                max_context_tokens=16_384,
                supports_structured_output=True,
                supports_streaming=True,
            ),
        )
