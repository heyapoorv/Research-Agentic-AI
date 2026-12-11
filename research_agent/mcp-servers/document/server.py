"""
Document Research MCP Server — Main Entrypoint.

Provides robust fetching and extraction of PDFs and Web pages.
"""
import asyncio
import json

import structlog
from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
import mcp.types as types
from mcp.server.stdio import stdio_server

from providers.pdf_processor import PdfProcessor
from providers.web_processor import WebProcessor

logger = structlog.get_logger(__name__)

server = Server("document-mcp-server")
pdf_processor = PdfProcessor()
web_processor = WebProcessor()


async def handle_list_tools() -> list[types.Tool]:
    """List available tools."""
    return [
        types.Tool(
            name="read_pdf",
            description="Downloads a PDF, extracts text, and returns metadata and chunks with provenance.",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "chunk_size": {"type": "integer", "default": 1000},
                    "chunk_overlap": {"type": "integer", "default": 100}
                },
                "required": ["url"]
            }
        ),
        types.Tool(
            name="get_pdf_page",
            description="Extracts raw text from a specific page of a PDF URL.",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "page_number": {"type": "integer", "minimum": 1}
                },
                "required": ["url", "page_number"]
            }
        ),
        types.Tool(
            name="fetch_webpage",
            description="Fetches a webpage, cleans HTML, and returns metadata and text chunks.",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "chunk_size": {"type": "integer", "default": 1000},
                    "chunk_overlap": {"type": "integer", "default": 100}
                },
                "required": ["url"]
            }
        ),
        types.Tool(
            name="extract_document",
            description="Auto-detects document type (PDF or web) from URL and performs full extraction.",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "chunk_size": {"type": "integer", "default": 1000},
                    "chunk_overlap": {"type": "integer", "default": 100}
                },
                "required": ["url"]
            }
        )
    ]


async def handle_call_tool(
    name: str, arguments: dict | None
) -> list[types.TextContent | types.ImageContent | types.EmbeddedResource]:
    """Execute a tool request."""
    if not arguments:
        arguments = {}

    url = arguments.get("url")
    if not url:
        raise ValueError("Missing required argument 'url'")

    chunk_size = arguments.get("chunk_size", 1000)
    chunk_overlap = arguments.get("chunk_overlap", 100)

    try:
        if name == "read_pdf":
            pdf_bytes = await pdf_processor.download_pdf(url)
            processed = pdf_processor.process_pdf_bytes(
                pdf_bytes, source_id=url, chunk_size=chunk_size, chunk_overlap=chunk_overlap
            )
            out_data = processed.model_dump()

        elif name == "get_pdf_page":
            page_num = arguments.get("page_number")
            if not page_num:
                raise ValueError("Missing required argument 'page_number'")
            pdf_bytes = await pdf_processor.download_pdf(url)
            text = pdf_processor.get_page_text(pdf_bytes, page_number=page_num)
            out_data = {"url": url, "page_number": page_num, "text": text}

        elif name == "fetch_webpage":
            html = await web_processor.fetch_webpage(url)
            processed = web_processor.process_html(
                html, source_url=url, chunk_size=chunk_size, chunk_overlap=chunk_overlap
            )
            out_data = processed.model_dump()
            out_data["url"] = url
            out_data["title"] = processed.metadata.title
            out_data["text"] = "\n\n".join(c.text for c in processed.chunks)

        elif name == "extract_document":
            if url.lower().endswith(".pdf"):
                pdf_bytes = await pdf_processor.download_pdf(url)
                processed = pdf_processor.process_pdf_bytes(
                    pdf_bytes, source_id=url, chunk_size=chunk_size, chunk_overlap=chunk_overlap
                )
            else:
                html = await web_processor.fetch_webpage(url)
                processed = web_processor.process_html(
                    html, source_url=url, chunk_size=chunk_size, chunk_overlap=chunk_overlap
                )
            out_data = processed.model_dump()
        else:
            raise ValueError(f"Unknown tool: {name}")

        return [
            types.TextContent(
                type="text",
                text=json.dumps(out_data)
            )
        ]
    except Exception as exc:
        logger.error("tool_execution_failed", tool=name, url=url, error=str(exc))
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
    logger.info("Starting Document MCP Server over HTTP (FastAPI)")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)

if __name__ == "__main__":
    main()
