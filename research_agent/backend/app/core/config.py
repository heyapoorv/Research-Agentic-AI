"""
Application configuration.
All settings are loaded exclusively from environment variables / .env file.
Application startup will fail with a clear error if a required production secret is missing.
"""
from __future__ import annotations

import os
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ── Application ────────────────────────────────────────────────────────
    app_env: Literal["development", "staging", "production"] = "development"
    app_name: str = "research-agentic-ai"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_v1_prefix: str = "/api/v1"
    debug: bool = False

    # Backward compat alias
    @property
    def environment(self) -> str:
        return self.app_env

    # ── Database ────────────────────────────────────────────────────────────
    # asyncpg driver for async SQLAlchemy
    database_url: str = "postgresql+asyncpg://postgres:postgres@postgres:5432/research_agent"

    # ── Redis ───────────────────────────────────────────────────────────────
    redis_url: str = "redis://redis:6379/0"

    # ── Qdrant ──────────────────────────────────────────────────────────────
    qdrant_url: str = "http://qdrant:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "research_evidence"

    # ── Object Storage (MinIO / S3) ─────────────────────────────────────────
    s3_endpoint: str = "http://minio:9000"
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_bucket: str = "research-documents"
    s3_region: str = "us-east-1"

    # ── LLM — Google Gemini ─────────────────────────────────────────────────
    gemini_api_key: str | None = None
    gemini_primary_model: str = "gemini-3.6-flash"
    gemini_fast_model: str = "gemini-3.6-flash-lite"
    gemini_reasoning_model: str = "gemini-3.6-flash"  # upgrade to flash-thinking when available

    # ── Defaults ────────────────────────────────────────────────────────────
    default_llm_provider: str = "gemini"
    default_llm_model: str = "gemini-3.6-flash"

    # ── Search — Tavily ─────────────────────────────────────────────────────
    tavily_api_key: str | None = None

    # ── MCP Servers ─────────────────────────────────────────────────────────
    search_mcp_url: str | None = None
    document_mcp_url: str | None = None
    knowledge_mcp_url: str | None = None
    citation_mcp_url: str | None = None
    omniroute_mcp_url: str | None = None

    # ── Auth ────────────────────────────────────────────────────────────────
    jwt_secret: str = "change-me-in-production-this-is-not-safe"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Backward-compat alias
    @property
    def secret_key(self) -> str:
        return self.jwt_secret

    # ── Observability — LangSmith ───────────────────────────────────────────
    langchain_tracing_v2: bool = False
    langchain_api_key: str | None = None
    langchain_project: str = "research-agentic-ai"

    # Backward-compat aliases
    @property
    def langsmith_api_key(self) -> str | None:
        return self.langchain_api_key

    @property
    def langsmith_project(self) -> str:
        return self.langchain_project

    @property
    def langsmith_tracing_enabled(self) -> bool:
        return self.langchain_tracing_v2

    # ── Research Budgets ────────────────────────────────────────────────────
    max_research_iterations: int = 3
    max_search_calls: int = 12
    max_results_per_search: int = 8
    max_sources: int = 40
    max_tool_calls: int = 40
    max_runtime_seconds: int = 600
    max_llm_calls: int = 30
    max_tokens_per_run: int | None = None
    max_estimated_cost: float | None = None

    # ── Celery (async worker) ───────────────────────────────────────────────
    celery_broker_url: str = "redis://redis:6379/1"
    celery_result_backend: str = "redis://redis:6379/2"

    # ── Rate Limiting ───────────────────────────────────────────────────────
    rate_limit_requests_per_minute: int = 60

    # ── CORS ────────────────────────────────────────────────────────────────
    cors_allowed_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            if v.startswith("["):
                import json
                return json.loads(v)
            return [i.strip() for i in v.split(",") if i.strip()]
        return v

    # ── Frontend (only VITE_ prefix is forwarded to the browser) ───────────
    # These are server-side only — see vite.config.ts for the exposed subset
    vite_api_base_url: str = "http://localhost:8000"
    vite_sse_base_url: str = "http://localhost:8000"

    @model_validator(mode="after")
    def warn_missing_secrets_in_production(self) -> "Settings":
        if self.app_env == "production":
            required = {
                "gemini_api_key": self.gemini_api_key,
                "tavily_api_key": self.tavily_api_key,
                "jwt_secret": self.jwt_secret,
            }
            missing = [k for k, v in required.items() if not v or v.startswith("change-me")]
            if missing:
                raise ValueError(
                    f"PRODUCTION STARTUP FAILED — required secrets not set: {missing}. "
                    "Set these environment variables before starting."
                )
        return self

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # Allow case-insensitive env var names
        case_sensitive=False,
    )


settings = Settings()

# ── Activate LangSmith tracing if configured ─────────────────────────────────
if settings.langchain_tracing_v2 and settings.langchain_api_key:
    os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
    os.environ.setdefault("LANGCHAIN_API_KEY", settings.langchain_api_key)
    os.environ.setdefault("LANGCHAIN_PROJECT", settings.langchain_project)
