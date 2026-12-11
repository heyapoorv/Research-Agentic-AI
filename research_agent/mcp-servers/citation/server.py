"""
Citation MCP Server — Main Entrypoint.

Exposes citation resolution and validation capabilities via the Model Context Protocol.
"""
import asyncio
import json
import structlog
from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
import mcp.types as types
from mcp.server.stdio import stdio_server

logger = structlog.get_logger(__name__)

server = Server("citation-mcp-server")

async def handle_list_tools() -> list[types.Tool]:
    """List available tools."""
    return [
        types.Tool(
            name="resolve_citation",
            description="Parse a raw citation string and resolve it to a URL or formatted reference.",
            inputSchema={
                "type": "object",
                "properties": {
                    "raw_citation": {"type": "string"},
                    "style": {"type": "string", "default": "apa"}
                },
                "required": ["raw_citation"]
            }
        ),
        types.Tool(
            name="validate_citation",
            description="Check whether a cited source actually supports the claim being made.",
            inputSchema={
                "type": "object",
                "properties": {
                    "claim_text": {"type": "string"},
                    "citation_url": {"type": "string"}
                },
                "required": ["claim_text", "citation_url"]
            }
        )
    ]

async def handle_call_tool(
    name: str, arguments: dict | None
) -> list[types.TextContent | types.ImageContent | types.EmbeddedResource]:
    """Execute a tool request."""
    if not arguments:
        arguments = {}

    try:
        if name == "resolve_citation":
            raw = arguments.get("raw_citation")
            if not raw:
                raise ValueError("Missing raw_citation")
            style = arguments.get("style", "apa")
            
            # Stub implementation
            out_data = {
                "citation": {
                    "raw": raw,
                    "formatted": f"[{style.upper()}] {raw}",
                    "source_found": False
                }
            }
            
        elif name == "validate_citation":
            claim_text = arguments.get("claim_text")
            citation_url = arguments.get("citation_url")
            if not claim_text or not citation_url:
                raise ValueError("Missing claim_text or citation_url")
            
            # Stub implementation
            out_data = {
                "claim_text": claim_text,
                "citation_url": citation_url,
                "is_valid": True,
                "confidence": 0.5,
                "reasoning": "Local stub: validation not yet implemented.",
                "source_supports_claim": True
            }
        else:
            raise ValueError(f"Unknown tool: {name}")

        return [
            types.TextContent(
                type="text",
                text=json.dumps(out_data)
            )
        ]
    except Exception as exc:
        logger.error("tool_execution_failed", tool=name, error=str(exc))
        raise

import os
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
    logger.info("Starting Citation MCP Server over HTTP (FastAPI)")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
