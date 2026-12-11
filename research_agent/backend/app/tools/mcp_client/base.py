"""
MCPClient — abstract interface for MCP server communication.

Agents and tools never import a concrete client; they use this interface.
Two implementations exist:
  - LocalMCPClient   (routes calls to local adapter functions, no HTTP)
  - HttpMCPClient    (calls a real MCP server over HTTP)
"""
from __future__ import annotations

import abc
from typing import Any


class MCPClient(abc.ABC):
    """Abstract MCP client. All tool adapters depend on this interface."""

    @abc.abstractmethod
    async def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        timeout_seconds: float = 30.0,
    ) -> dict[str, Any]:
        """
        Invoke a named tool with the given arguments.

        Returns:
            A dict matching the tool's output contract.

        Raises:
            MCPToolError: on tool execution failure.
            MCPConnectionError: on transport failure.
        """

    @abc.abstractmethod
    async def list_tools(self) -> list[dict[str, Any]]:
        """Return the list of tools available on this MCP server."""

    @abc.abstractmethod
    async def health_check(self) -> bool:
        """Return True if the MCP server/adapter is reachable."""


# ── MCP-specific errors ───────────────────────────────────────────────────────

class MCPError(Exception):
    """Base MCP error."""
    def __init__(self, message: str, tool_name: str | None = None):
        super().__init__(message)
        self.tool_name = tool_name


class MCPToolError(MCPError):
    """The tool was reached but execution failed."""


class MCPConnectionError(MCPError):
    """Could not connect to the MCP server."""


class MCPPermissionError(MCPError):
    """The agent lacks permission to call this tool."""
