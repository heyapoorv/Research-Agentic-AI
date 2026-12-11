# Security Architecture

## 1. Security Boundaries
- **External vs Internal**: The API Gateway acts as the strict boundary between the untrusted internet (Frontend clients) and the trusted internal network (Agents, MCP Servers, Databases).
- **Agent vs Tool**: Agents are treated as untrusted runtime environments (susceptible to prompt injection). They operate with least-privilege access to MCP Tools.

## 2. Agent/Tool Permissions
- **RBAC for Agents**: Agents do not have blanket access to all tools.
- The `Planner Agent` cannot execute searches.
- The `Search Agent` cannot write reports.
- Tools are scoped to the specific LangGraph node executing them.
- **Read/Write Restrictions**: The system is read-heavy. Write access to PostgreSQL and Qdrant is strictly managed by Application Services, not directly by agents.

## 3. Configuration and Secrets Management
- No secrets (API keys, DB credentials) shall be hardcoded or checked into version control.
- All secrets are managed via `.env` files (in dev) and injected as environment variables (via Docker/K8s Secrets in production).
- Validated at startup using `Pydantic Settings`.

## 4. Authentication + RBAC
- **User Auth**: JWT-based authentication for all frontend-to-API communication.
- **Role-Based Access Control**: Standard users can create and view their own research sessions. Admin users can view telemetry and override system prompts.
- **Session Isolation**: PostgreSQL row-level security (or application-level tenancy checks) guarantees a user can only access their own `session_id` data.
