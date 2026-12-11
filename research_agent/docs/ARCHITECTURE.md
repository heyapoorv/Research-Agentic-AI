# Architecture

## 1. Target Architecture
The system employs a layered, microservice-inspired architecture built around the Model Context Protocol (MCP) and LangGraph.

**Flow:**
React + TypeScript + Tailwind -> API Gateway -> FastAPI -> Research Application Service -> Agent Gateway -> LangGraph -> Agents -> MCP Clients -> MCP Servers -> External Services.

## 2. LLM Provider Abstraction
- All interactions with LLMs must occur through a unified interface (e.g., `BaseChatModel` from LangChain).
- **Requirement**: The system must support hot-swapping providers (OpenAI, Anthropic, local Ollama) via configuration without modifying agent logic.
- **Fallback Mechanism**: High-tier models (e.g., GPT-4o) should have automatic fallbacks to lower-tier or alternative models if rate-limited.

## 3. Search Provider Abstraction
- Search capabilities are isolated within a dedicated Search MCP Server.
- The underlying engine (Tavily, Google, Bing, DuckDuckGo) is injected via configuration.
- Standardized response schema: `[ { url, title, snippet, reliability_score } ]`.

## 4. Asynchronous Execution Strategy
- **Event-Driven**: Research tasks can be long-running. They must be executed asynchronously using Redis and background workers (Celery/ARQ/FastAPI BackgroundTasks).
- **Real-Time Updates**: Status updates are pushed to the frontend via Server-Sent Events (SSE) or WebSockets by hooking into LangGraph's streaming capabilities.

## 5. Scalability Strategy
- **Stateless API**: The FastAPI application must remain stateless to scale horizontally.
- **Stateful Runtime**: LangGraph state is persisted to PostgreSQL (via CheckpointSaver), allowing any worker node to pick up and resume an interrupted graph execution.
- **Parallel Research Agents**: The LangGraph structure must use parallel nodes (e.g., multiple Search and Extraction agents running concurrently for different sub-tasks).

## 6. MCP Integration Strategy
- We utilize the **Model Context Protocol (MCP)** to standardise how agents connect to data and tools.
- **Servers**:
  - `Search MCP`: Web search and SERP extraction.
  - `Document MCP`: PDF parsing and chunking.
  - `Knowledge MCP`: Qdrant vector retrieval.
  - `Citation MCP`: Managing references and bibliography generation.
