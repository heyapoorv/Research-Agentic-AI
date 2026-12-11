"""
Observability models: AgentEvent, ToolCall, AuditLog.
Every agent execution step is persisted for full traceability.
"""
from sqlalchemy import Enum as SAEnum, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, new_uuid
from app.models.enums import AgentEventType, ToolCallStatus


class AgentEvent(Base, TimestampMixin):
    """
    A single event emitted by an agent during a research run.
    Captures state transitions, LLM calls, errors, etc.
    """

    __tablename__ = "agent_events"
    __table_args__ = (
        Index("ix_agent_events_run_agent", "run_id", "agent_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_name: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[AgentEventType] = mapped_column(
        SAEnum(AgentEventType, values_callable=lambda obj: [e.value for e in obj]), nullable=False
    )
    # LangGraph node name (e.g. "planner_node")
    node_name: Mapped[str | None] = mapped_column(String(128))
    # Arbitrary JSON payload for the event
    payload_json: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    # Token usage (prompt + completion tokens, JSON encoded)
    token_usage_json: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column()

    run: Mapped["ResearchRun"] = relationship(back_populates="agent_events")  # noqa: F821
    tool_calls: Mapped[list["ToolCall"]] = relationship(
        back_populates="agent_event", cascade="all, delete-orphan"
    )


class ToolCall(Base, TimestampMixin):
    """Records a single MCP tool invocation made by an agent."""

    __tablename__ = "tool_calls"
    __table_args__ = (
        Index("ix_tool_calls_event_tool", "agent_event_id", "tool_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    agent_event_id: Mapped[str] = mapped_column(
        ForeignKey("agent_events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # MCP server that provided this tool
    mcp_server: Mapped[str | None] = mapped_column(String(255))
    input_json: Mapped[str | None] = mapped_column(Text)
    output_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ToolCallStatus] = mapped_column(
        SAEnum(ToolCallStatus, values_callable=lambda obj: [e.value for e in obj]), nullable=False, default=ToolCallStatus.PENDING
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column()
    retry_count: Mapped[int] = mapped_column(default=0, nullable=False)

    agent_event: Mapped["AgentEvent"] = relationship(back_populates="tool_calls")


class AuditLog(Base, TimestampMixin):
    """Immutable audit trail for significant system events (user actions, approvals, etc.)."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    resource_type: Mapped[str | None] = mapped_column(String(128))
    resource_id: Mapped[str | None] = mapped_column(String(36))
    details_json: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(64))

    user: Mapped["User | None"] = relationship(back_populates="audit_logs")  # noqa: F821
