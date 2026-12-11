"""
Unit tests for the LLM abstraction layer.

ALL tests use mock providers — no real API calls, no API keys required.
Tests verify:
  - Contract compliance of any LLMProvider implementation
  - Retry / fallback behaviour
  - Structured output with self-correction
  - Error normalisation
  - Token usage + latency tracking
"""
from __future__ import annotations

import json
from typing import AsyncIterator, Type
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import BaseModel

from app.llm.base import LLMProvider
from app.llm.factory import FallbackLLMProvider
from app.llm.schemas import (
    LLMAuthError,
    LLMContextLengthError,
    LLMError,
    LLMMessage,
    LLMProviderError,
    LLMRateLimitError,
    LLMRequest,
    LLMResponse,
    LLMTimeoutError,
    MessageRole,
    ModelMetadata,
    StreamChunk,
    TokenUsage,
)


# ── Test schema ──────────────────────────────────────────────────────────────

class ResearchPlan(BaseModel):
    title: str
    tasks: list[str]


# ── Mock provider ────────────────────────────────────────────────────────────

class MockLLMProvider(LLMProvider):
    """
    A fully controllable mock that satisfies the LLMProvider contract.
    Configure .response_content, .raise_error, or .stream_chunks before use.
    """

    provider_name = "mock"

    def __init__(
        self,
        response_content: str = "mock response",
        raise_error: LLMError | None = None,
        stream_chunks: list[str] | None = None,
        token_usage: TokenUsage | None = None,
        latency_ms: float = 10.0,
    ) -> None:
        self.response_content = response_content
        self.raise_error = raise_error
        self.stream_chunks = stream_chunks or ["hello", " world"]
        self.token_usage = token_usage or TokenUsage(
            prompt_tokens=100, completion_tokens=50, total_tokens=150
        )
        self.latency_ms = latency_ms
        self.generate_called = 0
        self.stream_called = 0

    def _make_response(self, content: str | None = None) -> LLMResponse:
        return LLMResponse(
            content=content or self.response_content,
            model="mock-model",
            provider=self.provider_name,
            token_usage=self.token_usage,
            latency_ms=self.latency_ms,
            finish_reason="stop",
        )

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.generate_called += 1
        if self.raise_error:
            raise self.raise_error
        return self._make_response()

    async def generate_structured(
        self, request: LLMRequest, schema: Type[BaseModel]
    ) -> tuple[BaseModel, LLMResponse]:
        if self.raise_error:
            raise self.raise_error
        parsed = schema.model_validate(json.loads(self.response_content))
        return parsed, self._make_response()

    async def stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        self.stream_called += 1
        if self.raise_error:
            raise self.raise_error
        for i, chunk in enumerate(self.stream_chunks):
            is_last = i == len(self.stream_chunks) - 1
            yield StreamChunk(delta=chunk, finish_reason="stop" if is_last else None)

    async def count_tokens(self, messages: list[LLMMessage]) -> int:
        return sum(len(m.content) for m in messages) // 4

    def model_metadata(self) -> ModelMetadata:
        return ModelMetadata(
            name="mock-model",
            provider=self.provider_name,
            max_context_tokens=128_000,
            supports_structured_output=True,
            supports_streaming=True,
        )


# ── Helper ────────────────────────────────────────────────────────────────────

def make_request(content: str = "What is AI?") -> LLMRequest:
    return LLMRequest(
        messages=[LLMMessage(role=MessageRole.USER, content=content)]
    )


# ── Basic contract tests ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_generate_returns_llm_response():
    provider = MockLLMProvider(response_content="AI is cool.")
    resp = await provider.generate(make_request())
    assert isinstance(resp, LLMResponse)
    assert resp.content == "AI is cool."
    assert resp.provider == "mock"
    assert resp.model == "mock-model"


@pytest.mark.asyncio
async def test_generate_tracks_token_usage():
    usage = TokenUsage(prompt_tokens=200, completion_tokens=100, total_tokens=300)
    provider = MockLLMProvider(token_usage=usage)
    resp = await provider.generate(make_request())
    assert resp.token_usage.prompt_tokens == 200
    assert resp.token_usage.completion_tokens == 100
    assert resp.token_usage.total_tokens == 300


@pytest.mark.asyncio
async def test_generate_tracks_latency():
    provider = MockLLMProvider(latency_ms=42.5)
    resp = await provider.generate(make_request())
    assert resp.latency_ms == 42.5


@pytest.mark.asyncio
async def test_model_metadata_returns_correct_shape():
    provider = MockLLMProvider()
    meta = provider.model_metadata()
    assert isinstance(meta, ModelMetadata)
    assert meta.max_context_tokens > 0
    assert isinstance(meta.supports_streaming, bool)


@pytest.mark.asyncio
async def test_count_tokens_returns_int():
    provider = MockLLMProvider()
    messages = [LLMMessage(role=MessageRole.USER, content="Hello world, this is a test.")]
    count = await provider.count_tokens(messages)
    assert isinstance(count, int)
    assert count > 0


# ── Structured output ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_generate_structured_returns_validated_model():
    valid_json = json.dumps({"title": "AI Research", "tasks": ["Read papers", "Summarize"]})
    provider = MockLLMProvider(response_content=valid_json)
    parsed, resp = await provider.generate_structured(make_request(), ResearchPlan)
    assert isinstance(parsed, ResearchPlan)
    assert parsed.title == "AI Research"
    assert "Read papers" in parsed.tasks


# ── Streaming ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_stream_yields_chunks():
    provider = MockLLMProvider(stream_chunks=["Hello", " ", "World"])
    chunks = []
    async for chunk in provider.stream(make_request()):
        chunks.append(chunk)
    assert len(chunks) == 3
    full_text = "".join(c.delta for c in chunks)
    assert full_text == "Hello World"


@pytest.mark.asyncio
async def test_stream_last_chunk_has_finish_reason():
    provider = MockLLMProvider(stream_chunks=["done"])
    last = None
    async for chunk in provider.stream(make_request()):
        last = chunk
    assert last is not None
    assert last.finish_reason == "stop"


# ── Error hierarchy ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_rate_limit_error_is_llm_error():
    err = LLMRateLimitError("rate limited", provider="mock")
    assert isinstance(err, LLMError)
    assert err.provider == "mock"


@pytest.mark.asyncio
async def test_generate_propagates_rate_limit_error():
    provider = MockLLMProvider(raise_error=LLMRateLimitError("429", provider="mock"))
    with pytest.raises(LLMRateLimitError):
        await provider.generate(make_request())


@pytest.mark.asyncio
async def test_generate_propagates_auth_error():
    provider = MockLLMProvider(raise_error=LLMAuthError("bad key", provider="mock"))
    with pytest.raises(LLMAuthError):
        await provider.generate(make_request())


# ── Fallback chain ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_fallback_uses_secondary_on_primary_failure():
    primary = MockLLMProvider(
        raise_error=LLMRateLimitError("primary failed", provider="mock-primary")
    )
    secondary = MockLLMProvider(response_content="fallback response")

    chain = FallbackLLMProvider([primary, secondary])
    resp = await chain.generate(make_request())
    assert resp.content == "fallback response"


@pytest.mark.asyncio
async def test_fallback_raises_if_all_fail():
    p1 = MockLLMProvider(raise_error=LLMRateLimitError("fail1", provider="m1"))
    p2 = MockLLMProvider(raise_error=LLMProviderError("fail2", provider="m2"))

    chain = FallbackLLMProvider([p1, p2])
    with pytest.raises(LLMProviderError):
        await chain.generate(make_request())


@pytest.mark.asyncio
async def test_fallback_does_not_retry_auth_error():
    """Auth errors must propagate immediately — no fallback attempted."""
    p1 = MockLLMProvider(raise_error=LLMAuthError("invalid key", provider="m1"))
    p2 = MockLLMProvider(response_content="should not reach here")

    chain = FallbackLLMProvider([p1, p2])
    with pytest.raises(LLMAuthError):
        await chain.generate(make_request())

    # p2 should never have been called
    assert p2.generate_called == 0


@pytest.mark.asyncio
async def test_fallback_does_not_retry_context_length_error():
    p1 = MockLLMProvider(raise_error=LLMContextLengthError("too long", provider="m1"))
    p2 = MockLLMProvider(response_content="should not reach here")

    chain = FallbackLLMProvider([p1, p2])
    with pytest.raises(LLMContextLengthError):
        await chain.generate(make_request())
    assert p2.generate_called == 0


@pytest.mark.asyncio
async def test_fallback_succeeds_on_third_provider():
    p1 = MockLLMProvider(raise_error=LLMRateLimitError("rate1", provider="m1"))
    p2 = MockLLMProvider(raise_error=LLMProviderError("err2", provider="m2"))
    p3 = MockLLMProvider(response_content="third provider works")

    chain = FallbackLLMProvider([p1, p2, p3])
    resp = await chain.generate(make_request())
    assert resp.content == "third provider works"


@pytest.mark.asyncio
async def test_fallback_requires_at_least_one_provider():
    with pytest.raises(ValueError):
        FallbackLLMProvider([])


# ── Factory ────────────────────────────────────────────────────────────────────

def test_factory_returns_llm_provider_instance():
    """Factory must return an LLMProvider subclass, even if the key is missing."""
    from app.llm.factory import get_llm_provider

    # Use env override to avoid needing a real API key
    with patch("app.core.config.settings") as mock_settings:
        mock_settings.default_llm_provider = "openai"
        mock_settings.default_llm_model = "gpt-4o"
        mock_settings.openai_api_key = "sk-test"
        mock_settings.environment = "test"

        # patch openai import so no real SDK is needed
        with patch.dict("sys.modules", {"openai": MagicMock()}):
            provider = get_llm_provider(
                provider_name="openai", model="gpt-4o", use_cache=False
            )
        assert isinstance(provider, LLMProvider)


def test_factory_raises_on_unknown_provider():
    from app.llm.factory import get_llm_provider

    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm_provider(provider_name="unknown_provider", use_cache=False)
