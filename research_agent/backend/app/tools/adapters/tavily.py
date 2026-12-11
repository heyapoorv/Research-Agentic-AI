"""
Tavily search tool adapter.

Replaces LocalSearchWebTool with a real Tavily API integration.
Agents never import this directly — they use the tool registry.
"""
from __future__ import annotations

import hashlib
from typing import Any

import httpx
import structlog

from app.tools.base import BaseTool
from app.tools.contracts.search import (
    SearchResult,
    SearchWebInput,
    SearchWebOutput,
)
from app.tools.schemas import (
    PermissionScope,
    RetryPolicy,
    RiskLevel,
    ToolMetadata,
    ToolResult,
    ToolStatus,
)

logger = structlog.get_logger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


class TavilySearchWebTool(BaseTool):
    """
    Production web search via Tavily API.

    Replaces the local stub. Tavily returns pre-filtered, research-quality results
    with snippets and metadata, eliminating the need to fetch every URL.

    Architecture:
        Agent → ToolExecutor → TavilySearchWebTool → Tavily API
    """

    metadata = ToolMetadata(
        name="search_web",
        display_name="Web Search (Tavily)",
        description=(
            "Search the web for information about a topic using Tavily. "
            "Returns a list of relevant URLs, titles, snippets, and metadata. "
            "Results are pre-filtered for quality and research relevance."
        ),
        backend="tavily",
        required_permissions=[PermissionScope.SEARCH_WEB],
        risk_level=RiskLevel.MEDIUM,
        timeout_seconds=20.0,
        retry_policy=RetryPolicy(max_attempts=3, base_delay_seconds=1.0),
        input_schema=SearchWebInput.model_json_schema(),
        tags=["search", "web", "tavily"],
    )

    def __init__(self, api_key: str | None = None) -> None:
        from app.core.config import settings
        self._api_key = api_key or settings.tavily_api_key
        if not self._api_key:
            raise ValueError(
                "TAVILY_API_KEY is not configured. "
                "Set TAVILY_API_KEY in your .env file."
            )

    async def execute(self, input_data: SearchWebInput) -> ToolResult:  # type: ignore[override]
        """Call Tavily search API and normalize results."""
        query = input_data.query
        num = min(input_data.num_results, 10)  # Tavily max per call

        payload: dict[str, Any] = {
            "api_key": self._api_key,
            "query": query,
            "max_results": num,
            "search_depth": "advanced",
            "include_answer": False,
            "include_raw_content": False,
        }

        try:
            async with httpx.AsyncClient(timeout=18.0) as client:
                response = await client.post(TAVILY_SEARCH_URL, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.FAILED,
                error=f"Tavily API timed out: {exc}",
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 401:
                logger.error("tavily_auth_error", status=401)
                return ToolResult(
                    tool_name=self.name,
                    status=ToolStatus.FAILED,
                    error="Tavily authentication failed — check TAVILY_API_KEY",
                )
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.FAILED,
                error=f"Tavily API error {exc.response.status_code}: {exc.response.text[:200]}",
            )
        except Exception as exc:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.FAILED,
                error=f"Unexpected error calling Tavily: {exc}",
            )

        raw_results: list[dict] = data.get("results", [])
        results: list[SearchResult] = []
        for r in raw_results:
            url = r.get("url", "")
            try:
                from urllib.parse import urlparse
                domain = urlparse(url).netloc
            except Exception:
                domain = ""

            results.append(
                SearchResult(
                    url=url,
                    title=r.get("title", ""),
                    snippet=r.get("content", "")[:500],
                    domain=domain,
                    relevance_score=r.get("score", 0.0),
                    published_date=r.get("published_date"),
                )
            )

        logger.info(
            "tavily_search_complete",
            query=query,
            results_returned=len(results),
        )

        output = SearchWebOutput(
            query=query,
            results=results,
            total_results_estimate=len(results),
            provider="tavily",
        )
        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=output.model_dump(),
        )
