"""
Omniroute MCP Server — Simple routing implementation.
Exposes LLM and Tool routing capabilities via the Model Context Protocol.
"""
import os
import structlog
from mcp.server import Server
import mcp.types as types
from fastapi import FastAPI, Request, HTTPException
import uvicorn
import json

logger = structlog.get_logger(__name__)
server = Server("omniroute-mcp-server")

async def handle_list_tools() -> list[types.Tool]:
    """List available tools."""
    return [
        types.Tool(
            name="route_llm",
            description="Route a prompt to the best available LLM based on cost/performance.",
            inputSchema={
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "The prompt to route."},
                    "preference": {"type": "string", "enum": ["cost", "performance", "speed"], "default": "performance"}
                },
                "required": ["prompt"]
            }
        )
    ]

async def handle_call_tool(name: str, arguments: dict | None) -> list[types.TextContent]:
    if not arguments:
        arguments = {}
    
    prompt = arguments.get("prompt")
    if not prompt:
        raise ValueError("Missing required argument 'prompt'")
        
    if name == "route_llm":
        # Simulate routing and fetching a response from an LLM
        response_data = {
            "routed_to": "gemini-1.5-pro",
            "response": f"Processed via Omniroute (simulated): {prompt[:50]}...",
            "cost": 0.001
        }
        return [types.TextContent(type="text", text=json.dumps(response_data))]
    else:
        raise ValueError(f"Unknown tool: {name}")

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
                "tools": [{"name": t.name, "description": t.description, "inputSchema": t.inputSchema} for t in tools]
            }
        }
    elif method == "tools/call":
        params = payload.get("params", {})
        tool_name = params.get("name")
        arguments = params.get("arguments", {})
        
        try:
            content_blocks = await handle_call_tool(tool_name, arguments)
            result_list = [{"type": "text", "text": block.text} for block in content_blocks if isinstance(block, types.TextContent)]
            return {"jsonrpc": "2.0", "id": payload.get("id", 1), "result": result_list}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": payload.get("id", 1), "error": {"code": -32000, "message": str(e)}}
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported method: {method}")

@app.get("/health")
def health():
    return {"status": "ok"}

def main():
    logger.info("Starting Omniroute MCP Server over HTTP (FastAPI)")
    port = int(os.environ.get("PORT", "8005"))
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
