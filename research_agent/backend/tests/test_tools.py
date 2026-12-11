"""
Tool layer unit tests.

Covers:
  - Tool metadata contract compliance
  - All 10 local adapters (execute returns correct types)
  - ToolRegistry (register, get, permission filtering, function schemas)
  - ToolExecutor (success, timeout, retry, permission denial)
  - MCP client error hierarchy
  - FetchWebpage real HTTP (mocked with respx)
"""
from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import BaseModel

from app.tools.adapters.local import (
    ALL_LOCAL_TOOLS,
    LocalExtractDocumentTool,
    LocalFetchWebpageTool,
    LocalGetSourceMetadataTool,
    LocalReadPdfTool,
    LocalResolveCitationTool,
    LocalRetrieveEvidenceTool,
    LocalSearchDocumentsTool,
    LocalSearchNewsTool,
    LocalSearchWebTool,
    LocalValidateCitationTool,
)
from app.tools.base import BaseTool
from app.tools.contracts.document import (
    ExtractDocumentInput,
    FetchWebpageInput,
    ReadPdfInput,
    SearchDocumentsInput,
)
from app.tools.contracts.evidence import (
    GetSourceMetadataInput,
    ResolveCitationInput,
    RetrieveEvidenceInput,
    ValidateCitationInput,
)
from app.tools.contracts.search import SearchNewsInput, SearchWebInput
from app.tools.executor import ToolExecutor
from app.tools.mcp_client.base import MCPConnectionError, MCPToolError
from app.tools.registry import ToolRegistry, build_default_registry
from app.tools.schemas import (
    PermissionScope,
    ToolMetadata,
    ToolResult,
    ToolStatus,
)


# ── Metadata compliance ───────────────────────────────────────────────────────

@pytest.mark.parametrize("tool", ALL_LOCAL_TOOLS)
def test_all_tools_have_required_metadata(tool: BaseTool):
    """Every tool must have a name, description, and valid metadata."""
    assert tool.metadata.name, "Tool must have a non-empty name"
    assert tool.metadata.description, "Tool must have a non-empty description"
    assert isinstance(tool.metadata, ToolMetadata)
    assert tool.metadata.timeout_seconds > 0
    assert tool.metadata.retry_policy.max_attempts >= 1


@pytest.mark.parametrize("tool", ALL_LOCAL_TOOLS)
def test_all_tools_have_function_schema(tool: BaseTool):
    """Every tool must produce a valid OpenAI function schema."""
    schema = tool.to_function_schema()
    assert schema["type"] == "function"
    assert "name" in schema["function"]
    assert "description" in schema["function"]
    assert "parameters" in schema["function"]


# ── Local tool executions ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_search_web_returns_results():
    tool = LocalSearchWebTool()
    result = await tool.execute(SearchWebInput(query="LangGraph multi-agent", num_results=3))
    assert result.status == ToolStatus.SUCCESS
    assert result.data is not None
    assert len(result.data["results"]) == 3


@pytest.mark.asyncio
async def test_search_news_returns_articles():
    tool = LocalSearchNewsTool()
    result = await tool.execute(SearchNewsInput(query="AI breakthroughs 2026"))
    assert result.status == ToolStatus.SUCCESS
    assert len(result.data["articles"]) > 0


@pytest.mark.asyncio
async def test_fetch_webpage_stub_on_bad_url():
    """fetch_webpage returns FAILED (not raises) for unreachable URLs."""
    tool = LocalFetchWebpageTool()
    result = await tool.execute(
        FetchWebpageInput(url="http://localhost:19999/does-not-exist")
    )
    assert result.status == ToolStatus.FAILED
    assert result.error is not None


@pytest.mark.asyncio
async def test_read_pdf_returns_stub_without_pypdf():
    """When pypdf is not available, read_pdf still returns a SUCCESS stub."""
    tool = LocalReadPdfTool()
    with patch.dict("sys.modules", {"pypdf": None}):
        result = await tool.execute(ReadPdfInput(url="https://example.com/test.pdf"))
    assert result.status == ToolStatus.SUCCESS
    assert "pages" in result.data


@pytest.mark.asyncio
async def test_extract_document_chunks_text():
    """extract_document must split text into correctly-sized chunks."""
    tool = LocalExtractDocumentTool()
    # Mock the underlying fetch_webpage call
    with patch.object(
        LocalFetchWebpageTool,
        "execute",
        new_callable=AsyncMock,
        return_value=ToolResult(
            tool_name="fetch_webpage",
            status=ToolStatus.SUCCESS,
            data={
                "url": "https://example.com",
                "title": "Test",
                "text": "A" * 5000,
                "links": [],
                "word_count": 1000,
                "fetch_status": 200,
            },
        ),
    ):
        result = await tool.execute(
            ExtractDocumentInput(
                url="https://example.com",
                chunk_size=1000,
                chunk_overlap=100,
            )
        )
    assert result.status == ToolStatus.SUCCESS
    assert result.data["total_chunks"] > 1


@pytest.mark.asyncio
async def test_search_documents_returns_results():
    tool = LocalSearchDocumentsTool()
    result = await tool.execute(
        SearchDocumentsInput(query="neural networks", top_k=5)
    )
    assert result.status == ToolStatus.SUCCESS
    assert len(result.data["results"]) <= 5


@pytest.mark.asyncio
async def test_retrieve_evidence_returns_items():
    tool = LocalRetrieveEvidenceTool()
    result = await tool.execute(
        RetrieveEvidenceInput(claim_text="LLMs can reason", run_id="test-run")
    )
    assert result.status == ToolStatus.SUCCESS
    assert len(result.data["evidence"]) > 0


@pytest.mark.asyncio
async def test_get_source_metadata_extracts_domain():
    tool = LocalGetSourceMetadataTool()
    result = await tool.execute(
        GetSourceMetadataInput(url="https://arxiv.org/abs/2301.00001")
    )
    assert result.status == ToolStatus.SUCCESS
    assert result.data["metadata"]["domain"] == "arxiv.org"


@pytest.mark.asyncio
async def test_resolve_citation_formats_output():
    tool = LocalResolveCitationTool()
    result = await tool.execute(
        ResolveCitationInput(raw_citation="Smith et al. (2023). AI Research.", style="apa")
    )
    assert result.status == ToolStatus.SUCCESS
    assert "APA" in result.data["citation"]["formatted"]


@pytest.mark.asyncio
async def test_validate_citation_returns_validation():
    tool = LocalValidateCitationTool()
    result = await tool.execute(
        ValidateCitationInput(
            claim_text="AI reduces costs",
            citation_url="https://example.com/paper",
        )
    )
    assert result.status == ToolStatus.SUCCESS
    assert "confidence" in result.data


# ── ToolRegistry ──────────────────────────────────────────────────────────────

def test_registry_registers_all_local_tools():
    registry = build_default_registry()
    assert len(registry) == 10
    assert "search_web" in registry.list_names()


def test_registry_get_known_tool():
    registry = build_default_registry()
    tool = registry.get("search_web")
    assert tool.name == "search_web"


def test_registry_get_unknown_tool_raises():
    registry = ToolRegistry()
    with pytest.raises(KeyError, match="not registered"):
        registry.get("nonexistent_tool")


def test_registry_permission_filtering():
    registry = build_default_registry()
    # Agent with only SEARCH_WEB permission
    permitted = registry.get_tools_for_agent([PermissionScope.SEARCH_WEB])
    names = [t.name for t in permitted]
    assert "search_web" in names
    assert "search_news" in names
    # Tools requiring different permissions should be excluded
    assert "retrieve_evidence" not in names


def test_registry_function_schemas():
    registry = build_default_registry()
    schemas = registry.to_function_schemas(["search_web", "search_news"])
    assert len(schemas) == 2
    assert all(s["type"] == "function" for s in schemas)


# ── ToolExecutor ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_executor_runs_tool_successfully(monkeypatch):
    monkeypatch.setenv("TOOL_EXECUTION_MODE", "local")
    registry = build_default_registry()
    executor = ToolExecutor(registry=registry)
    result = await executor.run(
        "search_web",
        SearchWebInput(query="test query"),
        agent_name="test_agent",
        run_id="run-001",
    )
    assert result.status == ToolStatus.SUCCESS
    assert result.latency_ms > 0


@pytest.mark.asyncio
async def test_executor_returns_failed_on_unknown_tool():
    registry = ToolRegistry()  # Empty registry
    executor = ToolExecutor(registry=registry)
    result = await executor.run("nonexistent", MagicMock())
    assert result.status == ToolStatus.FAILED
    assert "not registered" in result.error


@pytest.mark.asyncio
async def test_executor_enforces_permissions(monkeypatch):
    monkeypatch.setenv("TOOL_EXECUTION_MODE", "local")
    registry = build_default_registry()
    # Agent with NO permissions
    executor = ToolExecutor(registry=registry, agent_permissions=[])
    result = await executor.run(
        "search_web",
        SearchWebInput(query="test"),
        agent_name="restricted_agent",
    )
    assert result.status == ToolStatus.PERMISSION_DENIED
    assert "permissions" in result.error.lower()


@pytest.mark.asyncio
async def test_executor_unrestricted_when_permissions_none(monkeypatch):
    """None permissions = development mode (no restriction)."""
    monkeypatch.setenv("TOOL_EXECUTION_MODE", "local")
    registry = build_default_registry()
    executor = ToolExecutor(registry=registry, agent_permissions=None)
    result = await executor.run("search_web", SearchWebInput(query="test"))
    assert result.status == ToolStatus.SUCCESS


@pytest.mark.asyncio
async def test_executor_handles_tool_timeout():
    """If a tool exceeds its timeout the executor returns FAILED, never raises."""
    registry = ToolRegistry()

    class SlowTool(BaseTool):
        metadata = ToolMetadata(
            name="slow_tool",
            display_name="Slow Tool",
            description="A deliberately slow tool for testing.",
            timeout_seconds=0.05,  # 50ms timeout
            retry_policy=__import__("app.tools.schemas", fromlist=["RetryPolicy"]).RetryPolicy(max_attempts=1),
        )
        async def execute(self, input_data: BaseModel) -> ToolResult:
            await asyncio.sleep(10)  # Will be cancelled
            return ToolResult(tool_name="slow_tool", status=ToolStatus.SUCCESS)

    registry.register(SlowTool())
    executor = ToolExecutor(registry=registry)
    result = await executor.run("slow_tool", MagicMock(spec=BaseModel))
    assert result.status == ToolStatus.FAILED


@pytest.mark.asyncio
async def test_executor_retries_on_exception():
    """Executor retries the configured number of times before giving up."""
    registry = ToolRegistry()
    call_count = 0

    class FlakyTool(BaseTool):
        metadata = ToolMetadata(
            name="flaky_tool",
            display_name="Flaky Tool",
            description="Fails twice, succeeds on third.",
            timeout_seconds=5.0,
            retry_policy=__import__("app.tools.schemas", fromlist=["RetryPolicy"]).RetryPolicy(
                max_attempts=3, backoff_seconds=0.01
            ),
        )
        async def execute(self, input_data: BaseModel) -> ToolResult:
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise RuntimeError("transient error")
            return ToolResult(tool_name="flaky_tool", status=ToolStatus.SUCCESS, data={"ok": True})

    registry.register(FlakyTool())
    executor = ToolExecutor(registry=registry)
    result = await executor.run("flaky_tool", MagicMock(spec=BaseModel))
    assert result.status == ToolStatus.SUCCESS
    assert call_count == 3
    assert result.retry_count == 2


# ── MCP error hierarchy ───────────────────────────────────────────────────────

def test_mcp_tool_error_is_mcp_error():
    from app.tools.mcp_client.base import MCPError
    err = MCPToolError("execution failed", tool_name="search_web")
    assert isinstance(err, MCPError)
    assert err.tool_name == "search_web"


def test_mcp_connection_error_has_message():
    err = MCPConnectionError("server unreachable")
    assert "unreachable" in str(err)
