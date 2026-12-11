"""
HttpMCPClient — connects to a running MCP server over HTTP/HTTPS.

Format: MCP JSON-RPC over HTTP (standard MCP transport protocol).
Phase 6+ will use this to connect to the real search/document MCP servers.
"""
from __future__ import annotations

import json
from typing import Any

import httpx
import structlog

from app.tools.mcp_client.base import MCPClient, MCPConnectionError, MCPToolError

logger = structlog.get_logger(__name__)


class HttpMCPClient(MCPClient):
    """
    MCP client that communicates with an MCP server over HTTP.

    Implements a minimal MCP JSON-RPC call:
      POST /mcp
      { "method": "call_tool", "params": { "name": ..., "arguments": ... } }
    """

    def __init__(
        self,
        base_url: str,
        server_name: str,
        api_key: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._server_name = server_name
        self._timeout = timeout_seconds
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._http = httpx.AsyncClient(
            base_url=self._base_url,
            headers=headers,
            timeout=timeout_seconds,
        )

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        payload = {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
            "id": 1,
        }
        try:
            resp = await self._http.post(
                "/mcp",
                json=payload,
                timeout=timeout_seconds or self._timeout,
            )
            resp.raise_for_status()
            body = resp.json()
        except httpx.HTTPStatusError as exc:
            raise MCPConnectionError(
                f"MCP server '{self._server_name}' returned HTTP {exc.response.status_code}",
                tool_name=tool_name,
            ) from exc
        except httpx.RequestError as exc:
            raise MCPConnectionError(
                f"Could not connect to MCP server '{self._server_name}': {exc}",
                tool_name=tool_name,
            ) from exc

        if "error" in body:
            raise MCPToolError(
                f"Tool '{tool_name}' failed: {body['error'].get('message', 'unknown')}",
                tool_name=tool_name,
            )

        result = body.get("result", {})
        # MCP content blocks → parse JSON payload when structured, else flatten to {"content": ...}
        if isinstance(result, list):
            texts = [
                block.get("text", "")
                for block in result
                if block.get("type") == "text"
            ]
            joined = "\n".join(texts)
            if len(texts) == 1 and texts[0].lstrip().startswith("{"):
                try:
                    parsed = json.loads(texts[0])
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    pass
            return {"content": joined}
        return result

    async def list_tools(self) -> list[dict[str, Any]]:
        payload = {"jsonrpc": "2.0", "method": "tools/list", "params": {}, "id": 1}
        try:
            resp = await self._http.post("/mcp", json=payload)
            resp.raise_for_status()
            return resp.json().get("result", {}).get("tools", [])
        except Exception as exc:
            logger.warning("mcp_list_tools_failed", server=self._server_name, error=str(exc))
            return []

    async def health_check(self) -> bool:
        try:
            resp = await self._http.get("/health", timeout=5.0)
            return resp.status_code == 200
        except Exception:
            return False

    async def aclose(self) -> None:
        await self._http.aclose()
