"""
Unit tests for the Search MCP Server and providers.
"""
import pytest
from pydantic import BaseModel

from providers.base import SearchProvider, SearchResult


class MockSearchProvider(SearchProvider):
    @property
    def provider_name(self) -> str:
        return "mock_provider"

    async def search_web(self, query: str, num_results: int = 10, **kwargs) -> list[SearchResult]:
        results = [
            SearchResult(
                url=f"https://example.com/{i}",
                title=f"Result {i} for {query}",
                snippet="Snippet...",
                domain=self._extract_domain(f"https://example.com/{i}"),
            )
            for i in range(num_results)
        ]
        # Add a duplicate to test deduplication
        if num_results > 0:
            results.append(results[0])
        return self._deduplicate(results)

    async def search_news(self, query: str, num_results: int = 10, days_back: int = 30, **kwargs) -> list[SearchResult]:
        return [
            SearchResult(
                url=f"https://news.example.com/{i}",
                title=f"News {i}",
                snippet="News snippet...",
                domain="news.example.com",
                source_type="news",
            )
            for i in range(num_results)
        ]

    async def search_academic(self, query: str, num_results: int = 10, **kwargs) -> list[SearchResult]:
        return await self.search_web(f"{query} site:edu", num_results)


@pytest.mark.asyncio
async def test_domain_extraction():
    provider = MockSearchProvider()
    assert provider._extract_domain("https://www.example.com/path?q=1") == "www.example.com"
    assert provider._extract_domain("http://sub.domain.org") == "sub.domain.org"
    assert provider._extract_domain("invalid-url") == ""


@pytest.mark.asyncio
async def test_deduplication():
    provider = MockSearchProvider()
    # MockSearchProvider adds 1 deliberate duplicate
    results = await provider.search_web("test query", num_results=5)
    # The duplicate should be removed, leaving exactly 5 unique results
    assert len(results) == 5
    urls = [r.url for r in results]
    assert len(set(urls)) == len(urls)


@pytest.mark.asyncio
async def test_search_web_returns_correct_schema():
    provider = MockSearchProvider()
    results = await provider.search_web("AI agents", num_results=2)
    assert len(results) == 2
    for r in results:
        assert isinstance(r, SearchResult)
        assert r.domain == "example.com"
        assert r.source_type == "web"
        assert r.retrieval_timestamp is not None


@pytest.mark.asyncio
async def test_search_news_returns_correct_schema():
    provider = MockSearchProvider()
    results = await provider.search_news("AI agents", num_results=2)
    assert len(results) == 2
    for r in results:
        assert r.source_type == "news"


@pytest.mark.asyncio
async def test_search_academic_fallback():
    provider = MockSearchProvider()
    results = await provider.search_academic("Transformers", num_results=1)
    assert len(results) == 1
    # Mock uses the fallback pattern
    assert "site:edu" in results[0].title
