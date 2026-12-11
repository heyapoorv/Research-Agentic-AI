import asyncio
from app.tools.adapters.mcp import HttpMCPClient

async def run():
    print("Testing Search MCP...")
    client = HttpMCPClient("http://localhost:8001")
    try:
        tools = await client.list_tools()
        print(f"Tools from search-mcp: {[t.name for t in tools]}")
        if any(t.name == "search_web" for t in tools):
            print("Executing search_web through HTTP MCP...")
            result = await client.call_tool("search_web", {"query": "Latest AI agents news 2026"})
            print(f"Result length: len(result)")
            print("SUCCESS: Search MCP")
    except Exception as e:
        print(f"Search MCP error: {e}")

if __name__ == "__main__":
    asyncio.run(run())
