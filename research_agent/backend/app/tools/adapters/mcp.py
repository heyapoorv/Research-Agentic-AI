"""
MCP Tool Adapter.
Creates tool proxies that delegate to actual MCP servers via HttpMCPClient.
"""
from typing import Any
from pydantic import BaseModel

from app.tools.base import BaseTool
from app.tools.schemas import ToolMetadata, ToolResult, ToolStatus
from app.tools.mcp_client.http import HttpMCPClient
from app.tools.mcp_client.base import MCPToolError, MCPConnectionError


class MCPToolProxy(BaseTool):
    """
    A generic proxy that implements BaseTool but forwards execution
    to an MCP server via HttpMCPClient.
    """
    def __init__(self, metadata: ToolMetadata, client: HttpMCPClient):
        # Override backend to indicate this is MCP-backed
        modified_metadata = metadata.model_copy(update={"backend": "mcp"})
        self.metadata = modified_metadata
        self._client = client

    async def execute(self, input_data: BaseModel) -> ToolResult:
        try:
            result_data = await self._client.call_tool(
                tool_name=self.name,
                arguments=input_data.model_dump(exclude_none=True),
                timeout_seconds=self.metadata.timeout_seconds
            )
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.SUCCESS,
                data=result_data,
            )
        except (MCPToolError, MCPConnectionError) as e:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.FAILED,
                error=str(e),
            )
        except Exception as e:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.FAILED,
                error=f"Unexpected error in MCP call: {e}"
            )
