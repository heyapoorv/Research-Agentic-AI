"""
DuckDuckGo search provider.

Provides free web and news search without API keys.
Uses the 'duckduckgo-search' package.
"""
import asyncio
from typing import Any

import structlog

from providers.base import SearchProvider, SearchProviderError, SearchResult

logger = structlog.get_logger(__name__)


class DuckDuckGoProvider(SearchProvider):
    @property
    def provider_name(self) -> str:
        return "duckduckgo"

    async def search_web(
        self, query: str, num_results: int = 10, **kwargs: Any
    ) -> list[SearchResult]:
        try:
            from duckduckgo_search import DDGS
        except ImportError as exc:
            raise SearchProviderError("duckduckgo-search package is missing") from exc

        logger.info("ddg_search_web", query=query, max_results=num_results)
        try:
            # DDGS is synchronous; run in a thread to avoid blocking the event loop
            results = await asyncio.to_thread(self._sync_search_text, query, num_results)
            return self._deduplicate(results)
        except Exception as exc:
            raise SearchProviderError(f"DDG web search failed: {exc}") from exc

    async def search_news(
        self, query: str, num_results: int = 10, days_back: int = 30, **kwargs: Any
    ) -> list[SearchResult]:
        try:
            from duckduckgo_search import DDGS
        except ImportError as exc:
            raise SearchProviderError("duckduckgo-search package is missing") from exc

        logger.info("ddg_search_news", query=query, max_results=num_results)
        # DDG news accepts a 'timelimit' parameter ('d', 'w', 'm')
        timelimit = "m" if days_back > 7 else ("w" if days_back > 1 else "d")
        try:
            results = await asyncio.to_thread(self._sync_search_news, query, num_results, timelimit)
            return self._deduplicate(results)
        except Exception as exc:
            raise SearchProviderError(f"DDG news search failed: {exc}") from exc

    async def search_academic(
        self, query: str, num_results: int = 10, **kwargs: Any
    ) -> list[SearchResult]:
        # DDG doesn't have a specific academic search, so we do a web search restricted to scholar domains.
        academic_query = f"{query} site:edu OR site:ac.uk OR site:arxiv.org"
        logger.info("ddg_search_academic_fallback", query=academic_query)
        return await self.search_web(academic_query, num_results)

    def _sync_search_text(self, query: str, max_results: int) -> list[SearchResult]:
        from duckduckgo_search import DDGS

        out = []
        with DDGS() as ddgs:
            results = ddgs.text(query, max_results=max_results)
            if not results:
                return []
            for r in results:
                url = r.get("href", "")
                out.append(
                    SearchResult(
                        url=url,
                        title=r.get("title", ""),
                        snippet=r.get("body", ""),
                        domain=self._extract_domain(url),
                        source_type="web",
                    )
                )
        return out

    def _sync_search_news(self, query: str, max_results: int, timelimit: str) -> list[SearchResult]:
        from duckduckgo_search import DDGS

        out = []
        with DDGS() as ddgs:
            results = ddgs.news(query, max_results=max_results, timelimit=timelimit)
            if not results:
                return []
            for r in results:
                url = r.get("url", "")
                out.append(
                    SearchResult(
                        url=url,
                        title=r.get("title", ""),
                        snippet=r.get("body", ""),
                        domain=r.get("source", self._extract_domain(url)),
                        published_date=r.get("date"),
                        source_type="news",
                    )
                )
        return out
