"""
llm/__init__.py — public surface of the LLM abstraction package.

Agent code should only ever import from here.
"""
from app.llm.base import LLMProvider  # noqa: F401
from app.llm.factory import (  # noqa: F401
    FallbackLLMProvider,
    get_llm_provider,
    get_llm_provider_with_fallback,
)
from app.llm.schemas import (  # noqa: F401
    LLMError,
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
