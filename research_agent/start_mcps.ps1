$env:PYTHONPATH = "d:\PROJECTS\Reseach agentic ai\research_agent\mcp-servers\search"
$env:PORT="8001"
Start-Process -NoNewWindow -FilePath "python" -ArgumentList "`"d:\PROJECTS\Reseach agentic ai\research_agent\mcp-servers\search\server.py`""

$env:PYTHONPATH = "d:\PROJECTS\Reseach agentic ai\research_agent\mcp-servers\document"
$env:PORT="8002"
Start-Process -NoNewWindow -FilePath "python" -ArgumentList "`"d:\PROJECTS\Reseach agentic ai\research_agent\mcp-servers\document\server.py`""

$env:PYTHONPATH = "d:\PROJECTS\Reseach agentic ai\research_agent\mcp-servers\knowledge"
$env:PORT="8003"
Start-Process -NoNewWindow -FilePath "python" -ArgumentList "`"d:\PROJECTS\Reseach agentic ai\research_agent\mcp-servers\knowledge\server.py`""

$env:PYTHONPATH = "d:\PROJECTS\Reseach agentic ai\research_agent\mcp-servers\citation"
$env:PORT="8004"
Start-Process -NoNewWindow -FilePath "python" -ArgumentList "`"d:\PROJECTS\Reseach agentic ai\research_agent\mcp-servers\citation\server.py`""

Write-Host "MCP servers started with absolute paths and quotes"
