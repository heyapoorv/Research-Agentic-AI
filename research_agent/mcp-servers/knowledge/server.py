"""
Knowledge MCP Server — Main Entrypoint.

Exposes knowledge retrieval capabilities (Qdrant vector search) via the Model Context Protocol.
"""
import asyncio
import json
import structlog
from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
import mcp.types as types
from mcp.server.stdio import stdio_server

logger = structlog.get_logger(__name__)

server = Server("knowledge-mcp-server")

async def handle_list_tools() -> list[types.Tool]:
    """List available tools."""
    return [
        types.Tool(
            name="search_documents",
            description="Perform semantic similarity search across all indexed document chunks.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "top_k": {"type": "integer", "default": 5}
                },
                "required": ["query"]
            }
        ),
        types.Tool(
            name="retrieve_evidence",
            description="Find evidence passages that support or contradict a specific claim.",
            inputSchema={
                "type": "object",
                "properties": {
                    "claim_text": {"type": "string"},
                    "top_k": {"type": "integer", "default": 3}
                },
                "required": ["claim_text"]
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
        if name == "search_documents":
            query = arguments.get("query")
            if not query:
                raise ValueError("Missing query")
            top_k = arguments.get("top_k", 5)
            
            # Stub implementation (same as local adapter)
            stub_results = [
                {
                    "chunk_id": f"chunk-{i}",
                    "text": f"Relevant passage {i} about: {query[:60]}...",
                    "score": round(0.92 - i * 0.05, 3),
                    "source_url": f"https://example.com/source-{i}",
                    "source_title": f"Source Document {i}",
                    "chunk_index": i,
                }
                for i in range(min(top_k, 3))
            ]
            out_data = {
                "query": query,
                "results": stub_results,
                "total_returned": len(stub_results)
            }
            
        elif name == "retrieve_evidence":
            claim_text = arguments.get("claim_text")
            if not claim_text:
                raise ValueError("Missing claim_text")
            top_k = arguments.get("top_k", 3)
            
            # Stub implementation
            items = [
                {
                    "chunk_id": f"ev-{i}",
                    "text": f"Evidence passage {i} supporting: {claim_text[:60]}",
                    "score": round(0.88 - i * 0.06, 3),
                    "source_url": f"https://example.com/source-{i}",
                    "source_title": f"Supporting Source {i}",
                    "supports_claim": True,
                }
                for i in range(min(top_k, 2))
            ]
            out_data = {
                "claim_text": claim_text,
                "evidence": items,
                "total_found": len(items)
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
    logger.info("Starting Knowledge MCP Server over HTTP (FastAPI)")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
