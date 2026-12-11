"""
LLMProvider — abstract base class.

Every agent must type-hint against LLMProvider, never against a concrete class.
Concrete providers must implement all abstract methods.
"""
from __future__ import annotations

import abc
from typing import Any, AsyncIterator, Type

from pydantic import BaseModel

from app.llm.schemas import (
    LLMMessage,
    LLMRequest,
    LLMResponse,
    ModelMetadata,
    StreamChunk,
)


class LLMProvider(abc.ABC):
    """
    Provider-independent LLM interface.

    Design contract:
    - All methods are async.
    - Implementations handle retries, timeouts, and error normalisation internally.
    - `generate_structured` guarantees the return value validates against `schema`.
    - Implementations MUST populate `token_usage` and `latency_ms` in every response.
    """

    # Name of the provider (e.g. "openai", "gemini", "ollama").
    # Used in logging, traces, and LLMResponse.provider.
    provider_name: str = "unknown"

    @abc.abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """
        Send a chat completion request and return a single normalised response.

        Raises:
            LLMRateLimitError  — provider is rate-limiting
            LLMTimeoutError    — request timed out after all retries
            LLMAuthError       — bad API key
            LLMContextLengthError — prompt too long
            LLMProviderError   — any other provider-side error
        """

    @abc.abstractmethod
    async def generate_structured(
        self,
        request: LLMRequest,
        schema: Type[BaseModel],
    ) -> tuple[BaseModel, LLMResponse]:
        """
        Generate a response and parse+validate it against `schema`.

        Returns a (parsed_object, raw_response) tuple.
        If the provider returns invalid JSON the implementation must retry
        with a self-correction prompt before raising.

        Raises:
            LLMProviderError   — if structured output cannot be obtained after retries
        """

    @abc.abstractmethod
    async def stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        """
        Stream tokens as they are generated.

        Yields StreamChunk objects.  The last chunk will have finish_reason set.
        """

    @abc.abstractmethod
    async def count_tokens(self, messages: list[LLMMessage]) -> int:
        """
        Return an estimate of the token count for the given messages.
        Used pre-flight to detect context-window overflow.
        """

    @abc.abstractmethod
    def model_metadata(self) -> ModelMetadata:
        """
        Return static metadata about the model (context window, cost, capabilities).
        Synchronous — no I/O required.
        """
