"""
Google Gemini provider adapter.

Uses the google-generativeai SDK.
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

_MODEL_REGISTRY: dict[str, ModelMetadata] = {
    "gemini-3.6-flash": ModelMetadata(
        name="gemini-3.6-flash",
        provider="gemini",
        max_context_tokens=1_048_576,
        supports_structured_output=True,
        supports_streaming=True,
        supports_tool_calling=True,
        cost_per_1k_prompt_tokens=0.000075,
        cost_per_1k_completion_tokens=0.000300,
    ),
    "gemini-3.6-flash-lite": ModelMetadata(
        name="gemini-3.6-flash-lite",
        provider="gemini",
        max_context_tokens=1_048_576,
        supports_structured_output=True,
        supports_streaming=True,
        supports_tool_calling=True,
        cost_per_1k_prompt_tokens=0.000035,
        cost_per_1k_completion_tokens=0.000150,
    ),
    "gemini-2.0-flash": ModelMetadata(
        name="gemini-2.0-flash",
        provider="gemini",
        max_context_tokens=1_048_576,
        supports_structured_output=True,
        supports_streaming=True,
        supports_tool_calling=True,
        cost_per_1k_prompt_tokens=0.000075,
        cost_per_1k_completion_tokens=0.000300,
    ),
    "gemini-2.5-pro": ModelMetadata(
        name="gemini-2.5-pro",
        provider="gemini",
        max_context_tokens=1_048_576,
        supports_structured_output=True,
        supports_streaming=True,
        supports_tool_calling=True,
        cost_per_1k_prompt_tokens=0.00125,
        cost_per_1k_completion_tokens=0.010,
    ),
}


class GeminiProvider(LLMProvider):
    """Adapter for Google Gemini via google-generativeai SDK."""

    provider_name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.0-flash",
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
    ) -> None:
        try:
            import google.generativeai as genai
        except ImportError as exc:
            raise ImportError(
                "Install 'google-generativeai' to use GeminiProvider"
            ) from exc

        self._model_name = model
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        genai.configure(api_key=api_key)
        self._genai = genai

    def _to_gemini_contents(self, messages: list[LLMMessage]) -> tuple[str | None, list[dict]]:
        """Split system prompt from user/model turns."""
        system_prompt: str | None = None
        contents: list[dict] = []
        for msg in messages:
            if msg.role == MessageRole.SYSTEM:
                system_prompt = msg.content
            else:
                role = "model" if msg.role == MessageRole.ASSISTANT else "user"
                contents.append({"role": role, "parts": [{"text": msg.content}]})
        return system_prompt, contents

    def _normalise_error(self, exc: Exception) -> Exception:
        err_str = str(exc).lower()
        if "quota" in err_str or "rate" in err_str or "429" in err_str:
            return LLMRateLimitError(str(exc), provider=self.provider_name, original=exc)
        if "api_key" in err_str or "permission" in err_str or "401" in err_str:
            return LLMAuthError(str(exc), provider=self.provider_name, original=exc)
        if "context" in err_str or "token" in err_str:
            return LLMContextLengthError(str(exc), provider=self.provider_name, original=exc)
        return LLMProviderError(str(exc), provider=self.provider_name, original=exc)

    async def _raw_generate(self, request: LLMRequest) -> Any:
        import asyncio
        system_prompt, contents = self._to_gemini_contents(request.messages)

        generation_config: dict[str, Any] = {"temperature": request.temperature}
        if request.max_tokens:
            generation_config["max_output_tokens"] = request.max_tokens
        if request.json_mode:
            generation_config["response_mime_type"] = "application/json"
            if "response_schema" in request.extra:
                generation_config["response_schema"] = request.extra["response_schema"]

        model = self._genai.GenerativeModel(
            model_name=self._model_name,
            system_instruction=system_prompt,
            generation_config=generation_config,
        )
        try:
            # Gemini SDK is sync — run in threadpool to keep async context
            response = await asyncio.get_event_loop().run_in_executor(
                None, lambda: model.generate_content(contents)
            )
            return response
        except Exception as exc:
            raise self._normalise_error(exc) from exc

    async def generate(self, request: LLMRequest) -> LLMResponse:
        with LatencyTimer() as timer:
            resp = await with_retry(
                self._raw_generate,
                request,
                max_attempts=self._max_retries,
                timeout_seconds=self._timeout,
                provider_name=self.provider_name,
            )

        content = resp.text or ""
        # Gemini usage metadata
        usage_meta = getattr(resp, "usage_metadata", None)
        usage = TokenUsage(
            prompt_tokens=getattr(usage_meta, "prompt_token_count", 0),
            completion_tokens=getattr(usage_meta, "candidates_token_count", 0),
            total_tokens=getattr(usage_meta, "total_token_count", 0),
        )

        logger.info(
            "llm_generate",
            provider=self.provider_name,
            model=self._model_name,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            latency_ms=round(timer.ms, 2),
        )

        return LLMResponse(
            content=content,
            model=self._model_name,
            provider=self.provider_name,
            token_usage=usage,
            latency_ms=round(timer.ms, 2),
            finish_reason=str(getattr(resp.candidates[0], "finish_reason", "")) if resp.candidates else None,
        )

    async def generate_structured(
        self,
        request: LLMRequest,
        schema: Type[BaseModel],
    ) -> tuple[BaseModel, LLMResponse]:
        extra = dict(request.extra) if request.extra else {}
        
        extra = dict(request.extra) if request.extra else {}
        
        # We rely strictly on application/json mime type + prompt instructions
        # because the google.generativeai SDK's schema parser is very brittle.
        json_request = request.model_copy(update={"json_mode": True, "extra": extra})
        response = await self.generate(json_request)
        try:
            data = json.loads(response.content)
            parsed = schema.model_validate(data)
            return parsed, response
        except Exception as exc:
            raise LLMProviderError(
                f"Gemini structured output validation failed: {exc}",
                provider=self.provider_name,
                original=exc,
            ) from exc

    async def stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        import asyncio
        system_prompt, contents = self._to_gemini_contents(request.messages)
        model = self._genai.GenerativeModel(
            model_name=self._model_name,
            system_instruction=system_prompt,
        )
        try:
            responses = await asyncio.get_event_loop().run_in_executor(
                None, lambda: model.generate_content(contents, stream=True)
            )
            for chunk in responses:
                yield StreamChunk(delta=chunk.text or "")
        except Exception as exc:
            raise self._normalise_error(exc) from exc

    async def count_tokens(self, messages: list[LLMMessage]) -> int:
        import asyncio
        _, contents = self._to_gemini_contents(messages)
        model = self._genai.GenerativeModel(model_name=self._model_name)
        try:
            result = await asyncio.get_event_loop().run_in_executor(
                None, lambda: model.count_tokens(contents)
            )
            return result.total_tokens
        except Exception:
            # Fallback approximation
            return sum(len(m.content) for m in messages) // 4

    def model_metadata(self) -> ModelMetadata:
        return _MODEL_REGISTRY.get(
            self._model_name,
            ModelMetadata(
                name=self._model_name,
                provider=self.provider_name,
                max_context_tokens=1_000_000,
                supports_structured_output=True,
                supports_streaming=True,
            ),
        )
