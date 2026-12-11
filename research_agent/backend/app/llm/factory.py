"""
LLM provider factory and fallback chain.

Usage in agent code:
    from app.llm.factory import get_llm_provider
    llm = get_llm_provider()
    response = await llm.generate(request)

The factory reads provider/model from Settings so agent code
is completely decoupled from provider selection.
"""
from __future__ import annotations

import structlog
from typing import AsyncIterator, Type

from pydantic import BaseModel

from app.llm.base import LLMProvider
from app.llm.schemas import (
    LLMError,
    LLMMessage,
    LLMProviderError,
    LLMRequest,
    LLMResponse,
    ModelMetadata,
    StreamChunk,
)

logger = structlog.get_logger(__name__)

# ── Singleton cache ────────────────────────────────────────────────────────────
_provider_cache: dict[str, LLMProvider] = {}


def _build_provider(provider_name: str, model: str) -> LLMProvider:
    """Instantiate the correct provider based on the name string."""
    from app.core.config import settings  # deferred to avoid circular imports

    if provider_name == "openai":
        from app.llm.providers.openai import OpenAIProvider
        return OpenAIProvider(
            api_key=settings.openai_api_key or "missing",
            model=model,
        )
    elif provider_name == "gemini":
        from app.llm.providers.gemini import GeminiProvider
        gemini_key = settings.gemini_api_key
        if not gemini_key:
            raise ValueError(
                "GEMINI_API_KEY is not configured. "
                "Set GEMINI_API_KEY in your .env file to use the Gemini provider."
            )
        return GeminiProvider(api_key=gemini_key, model=model)
    elif provider_name == "ollama":
        from app.llm.providers.ollama import OllamaProvider
        ollama_url = getattr(settings, "ollama_base_url", "http://localhost:11434")
        return OllamaProvider(model=model, base_url=ollama_url)
    else:
        raise ValueError(
            f"Unknown LLM provider '{provider_name}'. "
            f"Supported: gemini, openai, ollama."
        )


def get_llm_provider(
    provider_name: str | None = None,
    model: str | None = None,
    use_cache: bool = True,
) -> LLMProvider:
    """
    Return a configured LLMProvider instance.

    Args:
        provider_name: Override the settings default (e.g. "gemini").
        model: Override the default model for the provider.
        use_cache: Return a cached instance for the same provider+model.

    The provider_name and model default to settings.default_llm_provider
    and settings.default_llm_model.
    """
    from app.core.config import settings  # deferred

    name = provider_name or settings.default_llm_provider
    mdl = model or settings.default_llm_model
    key = f"{name}:{mdl}"

    if use_cache and key in _provider_cache:
        return _provider_cache[key]

    provider = _build_provider(name, mdl)
    if use_cache:
        _provider_cache[key] = provider
    return provider


def get_llm_provider_with_fallback(
    primary: tuple[str, str],
    fallbacks: list[tuple[str, str]],
) -> "FallbackLLMProvider":
    """
    Build a FallbackLLMProvider that tries `primary` first, then `fallbacks` in order.

    Args:
        primary: (provider_name, model) for the primary provider.
        fallbacks: List of (provider_name, model) fallback pairs.

    Example:
        llm = get_llm_provider_with_fallback(
            primary=("openai", "gpt-4o"),
            fallbacks=[("gemini", "gemini-2.0-flash"), ("ollama", "llama3.1")],
        )
    """
    providers = [_build_provider(*primary)] + [_build_provider(*fb) for fb in fallbacks]
    return FallbackLLMProvider(providers)


# ── Fallback chain ─────────────────────────────────────────────────────────────

class FallbackLLMProvider(LLMProvider):
    """
    Tries providers in order. If the primary raises an LLMError, the next
    provider in the chain is attempted.
    Auth errors and context-length errors are NOT retried on fallback providers
    (they indicate a structural problem, not transient failure).
    """

    provider_name = "fallback_chain"

    def __init__(self, providers: list[LLMProvider]) -> None:
        if not providers:
            raise ValueError("FallbackLLMProvider requires at least one provider.")
        self._providers = providers

    async def generate(self, request: LLMRequest) -> LLMResponse:
        from app.llm.schemas import LLMAuthError, LLMContextLengthError

        last_exc: Exception | None = None
        for provider in self._providers:
            try:
                response = await provider.generate(request)
                return response
            except (LLMAuthError, LLMContextLengthError):
                raise  # These should never fall back
            except LLMError as exc:
                logger.warning(
                    "llm_fallback",
                    failed_provider=provider.provider_name,
                    error=str(exc),
                )
                last_exc = exc
                continue

        raise LLMProviderError(
            f"All providers in the fallback chain failed. Last error: {last_exc}",
            provider=self.provider_name,
            original=last_exc,
        )

    async def generate_structured(
        self, request: LLMRequest, schema: Type[BaseModel]
    ) -> tuple[BaseModel, LLMResponse]:
        from app.llm.schemas import LLMAuthError, LLMContextLengthError

        last_exc: Exception | None = None
        for provider in self._providers:
            try:
                return await provider.generate_structured(request, schema)
            except (LLMAuthError, LLMContextLengthError):
                raise
            except LLMError as exc:
                last_exc = exc
                continue

        raise LLMProviderError(
            f"All providers failed structured generation. Last: {last_exc}",
            provider=self.provider_name,
            original=last_exc,
        )

    async def stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        # For streaming, only try the first provider — fallback doesn't make
        # sense once we've started streaming tokens.
        async for chunk in self._providers[0].stream(request):
            yield chunk

    async def count_tokens(self, messages: list[LLMMessage]) -> int:
        return await self._providers[0].count_tokens(messages)

    def model_metadata(self) -> ModelMetadata:
        return self._providers[0].model_metadata()
