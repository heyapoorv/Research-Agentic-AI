"""
Ollama local model provider adapter.

Connects to a running Ollama instance via its REST API.
No cloud API key required — intended for local/air-gapped deployments.
Never import this directly from agent code.
Use app.llm.factory.get_llm_provider() instead.
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator, Type

import httpx
import structlog
from pydantic import BaseModel

from app.llm.base import LLMProvider
from app.llm.retry import with_retry
from app.llm.schemas import (
    LatencyTimer,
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


class OllamaProvider(LLMProvider):
    """
    Adapter for Ollama (https://ollama.ai) local model serving.
    Communicates via Ollama's OpenAI-compatible /api/chat endpoint.
    """

    provider_name = "ollama"

    def __init__(
        self,
        model: str = "llama3.1",
        base_url: str = "http://localhost:11434",
        timeout_seconds: float = 120.0,  # Local models can be slow
        max_retries: int = 2,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._http = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=timeout_seconds,
        )

    def _to_ollama_messages(self, messages: list[LLMMessage]) -> list[dict]:
        return [{"role": m.role.value, "content": m.content} for m in messages]

    def _normalise_error(self, exc: Exception) -> Exception:
        err_str = str(exc).lower()
        if isinstance(exc, httpx.TimeoutException):
            from app.llm.schemas import LLMTimeoutError
            return LLMTimeoutError(str(exc), provider=self.provider_name, original=exc)
        return LLMProviderError(str(exc), provider=self.provider_name, original=exc)

    async def _raw_generate(self, request: LLMRequest) -> dict:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._to_ollama_messages(request.messages),
            "stream": False,
            "options": {"temperature": request.temperature},
        }
        if request.max_tokens:
            payload["options"]["num_predict"] = request.max_tokens
        if request.json_mode:
            payload["format"] = "json"
        payload.update(request.extra)

        try:
            resp = await self._http.post("/api/chat", json=payload)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            raise LLMProviderError(
                f"Ollama API error {exc.response.status_code}: {exc.response.text}",
                provider=self.provider_name,
                original=exc,
            ) from exc
        except Exception as exc:
            raise self._normalise_error(exc) from exc

    async def generate(self, request: LLMRequest) -> LLMResponse:
        with LatencyTimer() as timer:
            data = await with_retry(
                self._raw_generate,
                request,
                max_attempts=self._max_retries,
                timeout_seconds=self._timeout,
                provider_name=self.provider_name,
            )

        content = data.get("message", {}).get("content", "")
        # Ollama eval_count = completion tokens, prompt_eval_count = prompt tokens
        usage = TokenUsage(
            prompt_tokens=data.get("prompt_eval_count", 0),
            completion_tokens=data.get("eval_count", 0),
            total_tokens=data.get("prompt_eval_count", 0) + data.get("eval_count", 0),
        )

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
            finish_reason=data.get("done_reason"),
            raw=data,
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
        except Exception as exc:
            raise LLMProviderError(
                f"Ollama structured output validation failed: {exc}",
                provider=self.provider_name,
                original=exc,
            ) from exc

    async def stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._to_ollama_messages(request.messages),
            "stream": True,
            "options": {"temperature": request.temperature},
        }
        try:
            async with self._http.stream("POST", "/api/chat", json=payload) as stream:
                async for line in stream.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    delta = data.get("message", {}).get("content", "")
                    done = data.get("done", False)
                    yield StreamChunk(
                        delta=delta,
                        finish_reason="stop" if done else None,
                    )
        except Exception as exc:
            raise self._normalise_error(exc) from exc

    async def count_tokens(self, messages: list[LLMMessage]) -> int:
        # Ollama does not expose a token-counting endpoint; use char approximation
        return sum(len(m.content) for m in messages) // 4

    def model_metadata(self) -> ModelMetadata:
        return ModelMetadata(
            name=self._model,
            provider=self.provider_name,
            max_context_tokens=8_192,   # Depends on the loaded model
            supports_structured_output=True,
            supports_streaming=True,
            supports_tool_calling=False,
        )

    async def aclose(self) -> None:
        """Close the underlying httpx client."""
        await self._http.aclose()
