"""
Search tool contracts: search_web and search_news.

These define the typed input/output schemas that agents use.
Agents import these types; they never see the underlying SDK.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, HttpUrl


# ── search_web ────────────────────────────────────────────────────────────────

class SearchWebInput(BaseModel):
    query: str = Field(..., description="The search query string.")
    num_results: int = Field(default=10, ge=1, le=50)
    language: str = Field(default="en")
    safe_search: bool = Field(default=True)


class SearchResult(BaseModel):
    url: str
    title: str
    snippet: str
    domain: str | None = None
    published_date: str | None = None
    relevance_score: float | None = None


class SearchWebOutput(BaseModel):
    query: str
    results: list[SearchResult]
    total_results_estimate: int | None = None
    provider: str                   # which search engine was used


# ── search_news ───────────────────────────────────────────────────────────────

class SearchNewsInput(BaseModel):
    query: str = Field(..., description="News search query.")
    num_results: int = Field(default=10, ge=1, le=50)
    days_back: int = Field(default=30, ge=1, le=365, description="Look back this many days.")
    language: str = Field(default="en")


class NewsArticle(BaseModel):
    url: str
    title: str
    snippet: str
    source_name: str | None = None
    published_at: str | None = None
    author: str | None = None


class SearchNewsOutput(BaseModel):
    query: str
    articles: list[NewsArticle]
    provider: str
