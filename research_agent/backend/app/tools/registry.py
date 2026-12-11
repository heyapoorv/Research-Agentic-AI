"""
ToolRegistry — maps tool names to BaseTool implementations.

The registry is the single source of truth for:
  - Which tools are available
  - Which backend (local/mcp) serves each tool
  - Permission checking

Agents call: registry.get("search_web")
"""
from __future__ import annotations

import structlog

from app.tools.base import BaseTool
from app.tools.schemas import PermissionScope, ToolMetadata

logger = structlog.get_logger(__name__)


class ToolRegistry:
    """
    Thread-safe (async-safe) tool registry.

    Usage:
        registry = ToolRegistry()
        registry.register(MyTool())
        tool = registry.get("search_web")
    """

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        if tool.name in self._tools:
            logger.warning("tool_already_registered", tool_name=tool.name, replacing=True)
        self._tools[tool.name] = tool
        logger.debug("tool_registered", tool_name=tool.name, backend=tool.metadata.backend)

    def register_all(self, tools: list[BaseTool]) -> None:
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> BaseTool:
        tool = self._tools.get(name)
        if tool is None:
            raise KeyError(f"Tool '{name}' is not registered. Available: {self.list_names()}")
        return tool

    def list_names(self) -> list[str]:
        return sorted(self._tools.keys())

    def list_metadata(self) -> list[ToolMetadata]:
        return [t.metadata for t in self._tools.values()]

    def get_tools_for_agent(self, permissions: list[PermissionScope]) -> list[BaseTool]:
        """Return tools whose required_permissions are all satisfied by the agent's permissions."""
        perm_set = set(permissions)
        return [
            t for t in self._tools.values()
            if all(p in perm_set for p in t.metadata.required_permissions)
        ]

    def to_function_schemas(self, names: list[str] | None = None) -> list[dict]:
        """
        Returns OpenAI function-calling schemas for the given tool names.
        If names is None, returns schemas for all registered tools.
        """
        tools = [self._tools[n] for n in names] if names else list(self._tools.values())
        return [t.to_function_schema() for t in tools]

    def __len__(self) -> int:
        return len(self._tools)


# ── Global default registry ────────────────────────────────────────────────────

def build_default_registry() -> ToolRegistry:
    """Build a ToolRegistry based on TOOL_EXECUTION_MODE."""
    import os
    from app.tools.adapters.local import ALL_LOCAL_TOOLS
    
    mode = os.environ.get("TOOL_EXECUTION_MODE", "mcp").lower()
    registry = ToolRegistry()
    
    if mode == "local":
        registry.register_all(ALL_LOCAL_TOOLS)
        logger.info("tool_registry_built", mode="local", tool_count=len(registry))
    else:
        # MCP Mode
        from app.tools.adapters.mcp import MCPToolProxy
        from app.tools.mcp_client.http import HttpMCPClient
        
        # Define server mappings (Server Name -> URL env var)
        # Using service names from docker-compose
        search_client = HttpMCPClient(
            base_url=os.environ.get("SEARCH_MCP_URL", "http://search-mcp:8001"),
            server_name="search-mcp"
        )
        document_client = HttpMCPClient(
            base_url=os.environ.get("DOCUMENT_MCP_URL", "http://document-mcp:8002"),
            server_name="document-mcp"
        )
        knowledge_client = HttpMCPClient(
            base_url=os.environ.get("KNOWLEDGE_MCP_URL", "http://knowledge-mcp:8003"),
            server_name="knowledge-mcp"
        )
        citation_client = HttpMCPClient(
            base_url=os.environ.get("CITATION_MCP_URL", "http://citation-mcp:8004"),
            server_name="citation-mcp"
        )
        
        server_mapping = {
            "search_web": search_client,
            "search_news": search_client,
            "search_academic": search_client,
            "fetch_webpage": document_client,
            "read_pdf": document_client,
            "get_pdf_page": document_client,
            "extract_document": document_client,
            "search_documents": knowledge_client,
            "retrieve_evidence": knowledge_client,
            "resolve_citation": citation_client,
            "validate_citation": citation_client,
        }
        
        # The local tools are still used for Metadata, ensuring security scopes remain identical
        for local_tool in ALL_LOCAL_TOOLS:
            if local_tool.name in server_mapping:
                client = server_mapping[local_tool.name]
                mcp_proxy = MCPToolProxy(metadata=local_tool.metadata, client=client)
                registry.register(mcp_proxy)
            else:
                # Fallback to local if no MCP server maps to it (e.g. get_source_metadata)
                registry.register(local_tool)
                
        logger.info("tool_registry_built", mode="mcp", tool_count=len(registry))

    return registry


# Module-level singleton — replace with DI in production (Phase 19)
_default_registry: ToolRegistry | None = None


def get_registry() -> ToolRegistry:
    global _default_registry
    if _default_registry is None:
        _default_registry = build_default_registry()
    return _default_registry
