"""
Tool abstraction core schemas.

Defines the vocabulary shared by the tool layer:
  ToolMetadata, RiskLevel, RetryPolicy, PermissionScope,
  ToolResult, ToolCall, ToolExecutionRecord
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# ── Permission / Risk taxonomy ────────────────────────────────────────────────

class PermissionScope(str, enum.Enum):
    """Coarse permissions that can be assigned to agents."""
    READ_WEB = "read:web"           # Fetch public web pages
    SEARCH_WEB = "search:web"       # Issue search queries
    READ_DOCUMENTS = "read:docs"    # Read/chunk uploaded documents
    SEARCH_DOCUMENTS = "search:docs"  # Vector-search indexed documents
    RETRIEVE_EVIDENCE = "retrieve:evidence"
    RESOLVE_CITATION = "resolve:citation"
    WRITE_REPORT = "write:report"   # Generate report content


class RiskLevel(str, enum.Enum):
    """
    Risk level of a tool call.
    LOW    = read-only, well-bounded output.
    MEDIUM = external HTTP, potential rate-limits or data quality issues.
    HIGH   = side-effects, writes, or calls with significant cost/latency.
    """
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# ── Retry policy ──────────────────────────────────────────────────────────────

class RetryPolicy(BaseModel):
    max_attempts: int = 3
    backoff_seconds: float = 1.0
    max_backoff_seconds: float = 30.0
    retryable_errors: list[str] = Field(
        default_factory=lambda: ["timeout", "rate_limit", "server_error"]
    )


# ── Tool metadata ─────────────────────────────────────────────────────────────

class ToolMetadata(BaseModel):
    """
    Static descriptor for a tool.
    Registered in ToolRegistry; never changes at runtime.
    """
    name: str                           # Unique machine-readable key, e.g. "search_web"
    display_name: str                   # Human-readable label
    description: str                    # Used as the tool description in agent prompts
    version: str = "1.0.0"
    # Which backend provides this tool: "local", "mcp", "api"
    backend: str = "local"
    # MCP server name (if backend == "mcp")
    mcp_server: str | None = None
    required_permissions: list[PermissionScope] = Field(default_factory=list)
    risk_level: RiskLevel = RiskLevel.MEDIUM
    timeout_seconds: float = 30.0
    retry_policy: RetryPolicy = Field(default_factory=RetryPolicy)
    # JSON Schema for the tool's input (for OpenAI function-calling format)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)


# ── Execution result ──────────────────────────────────────────────────────────

class ToolStatus(str, enum.Enum):
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    PERMISSION_DENIED = "permission_denied"
    RETRIED = "retried"


class ToolResult(BaseModel):
    """Normalised result returned by any tool execution."""
    tool_name: str
    status: ToolStatus
    data: Any | None = None          # The actual typed output (dict/list/str)
    error: str | None = None         # Human-readable error message on failure
    latency_ms: float = 0.0
    retry_count: int = 0
    # Raw response for debugging / LangSmith tracing
    raw: Any | None = None


# ── Audit record ─────────────────────────────────────────────────────────────

class ToolExecutionRecord(BaseModel):
    """Persisted record written to the tool_calls DB table."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tool_name: str
    agent_name: str
    run_id: str
    input_data: dict[str, Any]
    result: ToolResult
    executed_at: datetime = Field(default_factory=datetime.utcnow)
