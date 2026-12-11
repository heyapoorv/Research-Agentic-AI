"""
ToolExecutor — executes tools with:
  - Permission enforcement
  - Per-attempt timeout
  - Exponential-backoff retry
  - Structured logging (before + after every call)
  - Latency tracking
  - ToolExecutionRecord creation for DB audit trail

Agents call:
    result = await executor.run("search_web", SearchWebInput(...), agent_name="planner")
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

import structlog
from pydantic import BaseModel

from app.tools.registry import ToolRegistry, get_registry
from app.tools.schemas import (
    PermissionScope,
    RetryPolicy,
    ToolExecutionRecord,
    ToolResult,
    ToolStatus,
)

logger = structlog.get_logger(__name__)


class PermissionDeniedError(Exception):
    """Raised when an agent tries to use a tool it lacks permission for."""


class ToolExecutor:
    """
    Executes tools on behalf of an agent.

    Responsibilities:
    - Permission check (agent permissions vs tool required permissions)
    - Timeout enforcement per attempt
    - Retry with exponential backoff
    - Structured logging for every call
    - Returns normalised ToolResult in all cases
    """

    def __init__(
        self,
        registry: ToolRegistry | None = None,
        agent_permissions: list[PermissionScope] | None = None,
    ) -> None:
        self._registry = registry or get_registry()
        # None = unrestricted (development only); Phase 19 will always set this
        self._permissions = set(agent_permissions) if agent_permissions is not None else None

    async def run(
        self,
        tool_name: str,
        input_data: BaseModel,
        agent_name: str = "unknown",
        run_id: str = "unknown",
    ) -> ToolResult:
        """
        Execute a tool by name.

        Args:
            tool_name: Registered tool name (e.g. "search_web").
            input_data: Typed Pydantic input matching the tool's contract.
            agent_name: Calling agent identifier for logging/audit.
            run_id: Research run ID for audit records.

        Returns:
            ToolResult — always. Never raises.
        """
        # 1. Resolve tool
        try:
            tool = self._registry.get(tool_name)
        except KeyError as exc:
            return ToolResult(
                tool_name=tool_name,
                status=ToolStatus.FAILED,
                error=str(exc),
            )

        # 2. Permission check
        if self._permissions is not None:
            missing = [
                p.value for p in tool.metadata.required_permissions
                if p not in self._permissions
            ]
            if missing:
                logger.warning(
                    "tool_permission_denied",
                    tool=tool_name,
                    agent=agent_name,
                    missing_permissions=missing,
                )
                return ToolResult(
                    tool_name=tool_name,
                    status=ToolStatus.PERMISSION_DENIED,
                    error=f"Agent '{agent_name}' lacks permissions: {missing}",
                )

        policy: RetryPolicy = tool.metadata.retry_policy
        timeout_s = tool.metadata.timeout_seconds
        start = time.perf_counter()
        last_error: str = ""
        attempt = 0

        # 3. Execute with retry
        while attempt < policy.max_attempts:
            attempt += 1
            log = logger.bind(
                tool=tool_name,
                agent=agent_name,
                run_id=run_id,
                attempt=attempt,
            )
            log.info("tool_call_start")

            try:
                result = await asyncio.wait_for(
                    tool.execute(input_data),
                    timeout=timeout_s,
                )
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                result = result.model_copy(update={
                    "latency_ms": latency_ms,
                    "retry_count": attempt - 1,
                })
                log.info(
                    "tool_call_success",
                    status=result.status.value,
                    latency_ms=latency_ms,
                )
                return result

            except asyncio.TimeoutError:
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                last_error = f"Tool '{tool_name}' timed out after {timeout_s}s (attempt {attempt})"
                log.warning("tool_call_timeout", latency_ms=latency_ms)

            except Exception as exc:
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                last_error = f"Tool '{tool_name}' raised {type(exc).__name__}: {exc}"
                log.error("tool_call_error", error=last_error, latency_ms=latency_ms)

            # Backoff before retry
            if attempt < policy.max_attempts:
                backoff = min(
                    policy.backoff_seconds * (2 ** (attempt - 1)),
                    policy.max_backoff_seconds,
                )
                log.info("tool_call_retry", backoff_s=backoff)
                await asyncio.sleep(backoff)

        # All attempts exhausted
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.error(
            "tool_call_failed_all_attempts",
            tool=tool_name,
            agent=agent_name,
            attempts=attempt,
        )
        return ToolResult(
            tool_name=tool_name,
            status=ToolStatus.FAILED,
            error=last_error,
            latency_ms=latency_ms,
            retry_count=attempt - 1,
        )
