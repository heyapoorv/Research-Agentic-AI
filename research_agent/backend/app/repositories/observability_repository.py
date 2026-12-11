"""
AgentEventRepository and ToolCallRepository for observability tracing.
"""
from typing import Sequence

from sqlalchemy import select

from app.models.enums import AgentEventType, ToolCallStatus
from app.models.observability import AgentEvent, AuditLog, ToolCall
from app.repositories.base import BaseRepository


class AgentEventRepository(BaseRepository[AgentEvent]):
    model = AgentEvent

    async def list_for_run(self, run_id: str) -> Sequence[AgentEvent]:
        result = await self._session.execute(
            select(AgentEvent)
            .where(AgentEvent.run_id == run_id)
            .order_by(AgentEvent.created_at)
        )
        return result.scalars().all()

    async def create_event(
        self,
        run_id: str,
        agent_name: str,
        event_type: AgentEventType,
        node_name: str | None = None,
        payload_json: str | None = None,
    ) -> AgentEvent:
        event = AgentEvent(
            run_id=run_id,
            agent_name=agent_name,
            event_type=event_type,
            node_name=node_name,
            payload_json=payload_json,
        )
        return await self.create(event)


class ToolCallRepository(BaseRepository[ToolCall]):
    model = ToolCall

    async def create_tool_call(
        self,
        agent_event_id: str,
        tool_name: str,
        mcp_server: str | None = None,
        input_json: str | None = None,
    ) -> ToolCall:
        tc = ToolCall(
            agent_event_id=agent_event_id,
            tool_name=tool_name,
            mcp_server=mcp_server,
            input_json=input_json,
        )
        return await self.create(tc)

    async def mark_complete(
        self, tool_call_id: str, output_json: str, latency_ms: int
    ) -> ToolCall | None:
        tc = await self.get(tool_call_id)
        if tc:
            tc.output_json = output_json
            tc.status = ToolCallStatus.SUCCESS
            tc.latency_ms = latency_ms
            await self._session.flush()
        return tc

    async def mark_failed(self, tool_call_id: str, error: str, retry_count: int = 0) -> ToolCall | None:
        tc = await self.get(tool_call_id)
        if tc:
            tc.status = ToolCallStatus.FAILED
            tc.error_message = error
            tc.retry_count = retry_count
            await self._session.flush()
        return tc


class AuditLogRepository(BaseRepository[AuditLog]):
    model = AuditLog

    async def log(
        self,
        action: str,
        user_id: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        details_json: str | None = None,
        ip_address: str | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            action=action,
            user_id=user_id,
            resource_type=resource_type,
            resource_id=resource_id,
            details_json=details_json,
            ip_address=ip_address,
        )
        return await self.create(entry)
