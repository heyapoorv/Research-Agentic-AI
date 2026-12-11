"""
Search MCP Server — Main Entrypoint.

Exposes search capabilities via the Model Context Protocol.
"""
import asyncio
import os
import sys

import structlog
from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
import mcp.types as types
from mcp.server.stdio import stdio_server

from providers.duckduckgo import DuckDuckGoProvider

logger = structlog.get_logger(__name__)

# Initialize server
server = Server("search-mcp-server")

# Default to DuckDuckGo if no other provider is configured
provider = DuckDuckGoProvider()


async def handle_list_tools() -> list[types.Tool]:
    """List available tools."""
    return [
        types.Tool(
            name="search_web",
            description="Search the web for information about a topic.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The search query string."},
                    "num_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50},
                    "language": {"type": "string", "default": "en"},
                    "safe_search": {"type": "boolean", "default": True}
                },
                "required": ["query"]
            }
        ),
        types.Tool(
            name="search_news",
            description="Search recent news articles about a topic.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "News search query."},
                    "num_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50},
                    "days_back": {"type": "integer", "default": 30, "minimum": 1, "maximum": 365},
                    "language": {"type": "string", "default": "en"}
                },
                "required": ["query"]
            }
        ),
        types.Tool(
            name="search_academic",
            description="Search academic papers and scholar articles.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Academic search query."},
                    "num_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50}
                },
                "required": ["query"]
            }
        )
    ]


async def handle_call_tool(
    name: str, arguments: dict | None
) -> list[types.TextContent | types.ImageContent | types.EmbeddedResource]:
    """Execute a tool request."""
    if not arguments:
        arguments = {}

    query = arguments.get("query")
    if not query:
        raise ValueError("Missing required argument 'query'")

    num_results = arguments.get("num_results", 10)

    try:
        if name == "search_web":
            results = await provider.search_web(query, num_results=num_results)
        elif name == "search_news":
            days_back = arguments.get("days_back", 30)
            results = await provider.search_news(query, num_results=num_results, days_back=days_back)
        elif name == "search_academic":
            results = await provider.search_academic(query, num_results=num_results)
        else:
            raise ValueError(f"Unknown tool: {name}")

        # Format results as a JSON-dumped string within a TextContent block
        # For a production MCP server, you'd typically return JSON if the client expects structured data,
        # but MCP formally returns lists of content blocks.
        import json
        out_data = {
            "query": query,
            "results": [r.model_dump() for r in results],
            "provider": provider.provider_name
        }
        
        # The agent's MCPClient will flatten this or parse it directly
        return [
            types.TextContent(
                type="text",
                text=json.dumps(out_data)
            )
        ]
    except Exception as exc:
        logger.error("tool_execution_failed", tool=name, error=str(exc))
        # For MCP, throwing an exception is fine; the SDK wraps it in an error response.
        raise


from fastapi import FastAPI, Request, HTTPException
import uvicorn

app = FastAPI()

@app.post("/mcp")
async def mcp_endpoint(request: Request):
    payload = await request.json()
    method = payload.get("method")
    
    if method == "tools/list":
        tools = await handle_list_tools()
        return {
            "jsonrpc": "2.0",
            "id": payload.get("id", 1),
            "result": {
                "tools": [
                    {
                        "name": t.name,
                        "description": t.description,
                        "inputSchema": t.inputSchema
                    } for t in tools
                ]
            }
        }
    elif method == "tools/call":
        params = payload.get("params", {})
        tool_name = params.get("name")
        arguments = params.get("arguments", {})
        
        try:
            content_blocks = await handle_call_tool(tool_name, arguments)
            result_list = []
            for block in content_blocks:
                if isinstance(block, types.TextContent):
                    result_list.append({"type": "text", "text": block.text})
            
            return {
                "jsonrpc": "2.0",
                "id": payload.get("id", 1),
                "result": result_list
            }
        except Exception as e:
            return {
                "jsonrpc": "2.0",
                "id": payload.get("id", 1),
                "error": {"code": -32000, "message": str(e)}
            }
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported method: {method}")

@app.get("/health")
def health():
    return {"status": "ok"}

def main():
    logger.info("Starting Search MCP Server over HTTP (FastAPI)")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
