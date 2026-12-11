"""
System status endpoint.

GET /api/v1/system/status

Returns configuration health without exposing actual secrets.
Useful for operators to verify which API keys are configured.
"""
from fastapi import APIRouter

router = APIRouter(tags=["System"])


@router.get("/system/status", summary="Configuration status (no secrets exposed)")
async def system_status() -> dict:
    """
    Returns which API keys and services are configured.
    NEVER returns actual key values — only 'configured' or 'missing'.
    """
    from app.core.config import settings

    def _bool(val) -> str:
        return "configured" if val else "missing"

    return {
        "app": {
            "environment": settings.app_env,
            "version": "0.1.0",
        },
        "llm": {
            "provider": settings.default_llm_provider,
            "primary_model": settings.gemini_primary_model,
            "fast_model": settings.gemini_fast_model,
            "gemini_api_key": _bool(settings.gemini_api_key),
        },
        "search": {
            "tavily_api_key": _bool(settings.tavily_api_key),
        },
        "observability": {
            "langsmith_tracing": settings.langchain_tracing_v2,
            "langsmith_api_key": _bool(settings.langchain_api_key),
        },
        "object_storage": {
            "s3_endpoint": settings.s3_endpoint,
            "s3_access_key": _bool(settings.s3_access_key),
        },
        "budgets": {
            "max_iterations": settings.max_research_iterations,
            "max_search_calls": settings.max_search_calls,
            "max_sources": settings.max_sources,
            "max_tool_calls": settings.max_tool_calls,
            "max_runtime_seconds": settings.max_runtime_seconds,
            "max_llm_calls": settings.max_llm_calls,
        },
    }
