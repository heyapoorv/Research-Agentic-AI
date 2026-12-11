import pytest
import respx
import httpx
from app.tools.mcp_client.http import HttpMCPClient
from app.tools.mcp_client.base import MCPConnectionError, MCPToolError

@pytest.mark.asyncio
async def test_mcp_client_call_tool_success():
    client = HttpMCPClient(base_url="http://mock-mcp", server_name="mock")
    with respx.mock:
        respx.post("http://mock-mcp/mcp").mock(
            return_value=httpx.Response(200, json={
                "jsonrpc": "2.0",
                "result": [
                    {"type": "text", "text": '{"query":"test","results":[]}'}
                ]
            })
        )
        result = await client.call_tool("search_web", {"query": "test"})
        assert result == {"query": "test", "results": []}


@pytest.mark.asyncio
async def test_mcp_client_call_tool_plain_text():
    client = HttpMCPClient(base_url="http://mock-mcp", server_name="mock")
    with respx.mock:
        respx.post("http://mock-mcp/mcp").mock(
            return_value=httpx.Response(200, json={
                "jsonrpc": "2.0",
                "result": [
                    {"type": "text", "text": "plain text response"}
                ]
            })
        )
        result = await client.call_tool("search_web", {"query": "test"})
        assert result == {"content": "plain text response"}

@pytest.mark.asyncio
async def test_mcp_client_call_tool_error_response():
    client = HttpMCPClient(base_url="http://mock-mcp", server_name="mock")
    with respx.mock:
        respx.post("http://mock-mcp/mcp").mock(
            return_value=httpx.Response(200, json={
                "jsonrpc": "2.0",
                "error": {"code": -32000, "message": "Simulated error"}
            })
        )
        with pytest.raises(MCPToolError) as exc:
            await client.call_tool("search_web", {"query": "test"})
        assert "Simulated error" in str(exc.value)

@pytest.mark.asyncio
async def test_mcp_client_timeout():
    client = HttpMCPClient(base_url="http://mock-mcp", server_name="mock")
    with respx.mock:
        respx.post("http://mock-mcp/mcp").mock(
            side_effect=httpx.TimeoutException("Timeout")
        )
        with pytest.raises(MCPConnectionError) as exc:
            await client.call_tool("search_web", {"query": "test"})
        assert "Could not connect" in str(exc.value)

@pytest.mark.asyncio
async def test_mcp_client_health_check_success():
    client = HttpMCPClient(base_url="http://mock-mcp", server_name="mock")
    with respx.mock:
        respx.get("http://mock-mcp/health").mock(return_value=httpx.Response(200))
        is_healthy = await client.health_check()
        assert is_healthy is True

@pytest.mark.asyncio
async def test_mcp_client_health_check_fail():
    client = HttpMCPClient(base_url="http://mock-mcp", server_name="mock")
    with respx.mock:
        respx.get("http://mock-mcp/health").mock(return_value=httpx.Response(500))
        is_healthy = await client.health_check()
        assert is_healthy is False

def test_registry_mcp_mode(monkeypatch):
    monkeypatch.setenv("TOOL_EXECUTION_MODE", "mcp")
    from app.tools.registry import build_default_registry
    registry = build_default_registry()
    tool = registry.get("search_web")
    # In MCP mode, tool metadata should reflect backend="mcp"
    assert tool.metadata.backend == "mcp"
    # Fallback tool should still be local
    fallback_tool = registry.get("get_source_metadata")
    assert fallback_tool.metadata.backend == "local"
