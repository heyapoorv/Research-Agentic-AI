"""
SearchProvider — abstract base class.

Abstracts the underlying search vendor (DuckDuckGo, Brave, Serper, etc.).
Ensures uniform outputs matching the expected agent schema.
"""
import abc
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field


class SearchResult(BaseModel):
    """Uniform search result returned by any provider."""
    url: str
    title: str
    snippet: str
    domain: Optional[str] = None
    published_date: Optional[str] = None
    author: Optional[str] = None
    source_type: str = "web"
    relevance_score: Optional[float] = None
    retrieval_timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class SearchProviderError(Exception):
    """Raised when a search vendor fails."""


class SearchProvider(abc.ABC):
    """Interface for search vendors."""

    @property
    @abc.abstractmethod
    def provider_name(self) -> str:
        """Name of the provider, e.g. 'duckduckgo' or 'brave'"""

    @abc.abstractmethod
    async def search_web(
        self, query: str, num_results: int = 10, **kwargs: Any
    ) -> list[SearchResult]:
        """Perform a general web search."""

    @abc.abstractmethod
    async def search_news(
        self, query: str, num_results: int = 10, days_back: int = 30, **kwargs: Any
    ) -> list[SearchResult]:
        """Perform a news-specific search."""

    @abc.abstractmethod
    async def search_academic(
        self, query: str, num_results: int = 10, **kwargs: Any
    ) -> list[SearchResult]:
        """Perform an academic search (if supported)."""

    def _extract_domain(self, url: str) -> str:
        """Helper to extract domain from URL."""
        try:
            return urlparse(url).netloc
        except Exception:
            return ""

    def _deduplicate(self, results: list[SearchResult]) -> list[SearchResult]:
        """Remove exact duplicate URLs from results."""
        seen = set()
        deduped = []
        for r in results:
            if r.url not in seen:
                seen.add(r.url)
                deduped.append(r)
        return deduped
