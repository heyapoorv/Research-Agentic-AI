# Project Constitution

## 1. Architectural Principles
1. **Modularity via Abstraction**: Core logic must not depend on specific external providers (e.g., OpenAI, Google Search). All external dependencies must be abstracted behind interfaces.
2. **Determinism and Reproducibility**: Research processes must be traceable. Given the same inputs and seed (where applicable), the system should strive for reproducible behavior.
3. **Fail-Fast and Recover**: Agents and tools must anticipate failures (e.g., rate limits, network timeouts), log them structuredly, and employ intelligent retry/fallback mechanisms.
4. **Separation of Concerns**: UI, API Gateway, Agent Runtime, and Tool Execution exist in strictly separated layers.
5. **Observability First**: No silent failures. Every agent thought, tool execution, and state transition must be traced via LangSmith and structured logging.

## 2. Component Responsibilities & Boundaries

### Frontend
- **Responsibility**: User interaction, real-time visualization of agent progress, and rendering of the final report.
- **Boundary**: Communicates exclusively via the API Gateway using REST (actions) and WebSockets/SSE (real-time streaming).

### API Layer (Gateway / FastAPI)
- **Responsibility**: Authentication, rate limiting, request validation, routing, and translating HTTP/WS to internal domain events.
- **Boundary**: Depends on Application Services; has no direct knowledge of LangGraph state intricacies.

### Application Services
- **Responsibility**: Business logic, database interactions, session management, and coordination of the agent runtime.
- **Boundary**: Orchestrates between the API layer, Data layer, and Agent Gateway.

### Agent Gateway & Runtime
- **Responsibility**: Manages LangGraph state, transitions, memory, and persistence. Translates business intents into agent workflows.
- **Boundary**: Isolates the LangGraph state machine from the rest of the application backend.

### Agents
- **Responsibility**: Specialized cognitive nodes (Planner, Search, Extraction, Verification, Synthesis, Report).
- **Boundary**: Agents interact with the world strictly through MCP Clients and Tools. Agents do not directly query the DB or call external REST APIs.

### Tool & MCP Layer
- **Responsibility**: Model Context Protocol (MCP) servers act as standardized bridges to tools (Search, Document Processing, Knowledge Retrieval).
- **Boundary**: Completely decoupled from agent logic. Can be deployed as separate microservices.

### Data Layer
- **Responsibility**: Persistent storage of application state (PostgreSQL), embeddings (Qdrant), and caching/task queues (Redis).
- **Boundary**: Accessed only via Repository patterns/ORMs in the Application Services or specific Tool/MCP servers.

### Infrastructure
- **Responsibility**: Containerization, orchestration, secrets management, and deployments.
- **Boundary**: Docker Compose for local/dev, adaptable to Kubernetes for production.

## 3. Dependency Rules
- **Inward Dependency Rule**: Outer layers (API, Controllers) can depend on inner layers (Domain Models, Application Services). Inner layers must never depend on outer layers.
- **Agent Dependency**: Agents depend on Tool Abstractions, never on concrete Tool Implementations.
- **Data Lineage**: Every extracted claim must retain a hard reference (foreign key or URI metadata) to its source document/URL. No orphan claims.
