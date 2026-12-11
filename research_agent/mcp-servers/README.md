# MCP Servers

This directory hosts the standalone MCP (Model Context Protocol) server processes.

Each server is a separate Python application that exposes tools via the MCP protocol.
Agents connect through `HttpMCPClient` (see `backend/app/tools/mcp_client/http.py`).

## Server Roadmap

| Directory | Phase | Tools Exposed |
|---|---|---|
| `search/` | Phase 6 | `search_web`, `search_news` |
| `document/` | Phase 7 | `fetch_webpage`, `read_pdf`, `extract_document` |

## Architecture

```
Agent
  ↓  (tool name + typed input)
ToolExecutor
  ↓  (looks up tool in ToolRegistry)
BaseTool implementation
  ↓  (either LocalAdapter or MCPBackedTool)
HttpMCPClient  ──HTTP/JSON-RPC──►  MCP Server Process
                                      ↓
                                  Tool Provider
                                  (Serper, Brave, etc.)
```

## Swapping from Local → MCP

1. Implement an `MCPBackedTool` subclass that calls `HttpMCPClient.call_tool()`
2. Register it in the `ToolRegistry` under the same name as the local stub
3. The agent layer requires zero changes

## Running a Server Locally

```bash
cd mcp-servers/search
pip install -r requirements.txt
python server.py
```

Each server listens on `localhost:<port>` and responds to MCP JSON-RPC.
