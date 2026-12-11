"""
ResearchProject + ResearchRun + ResearchTask models.
"""
from sqlalchemy import Enum as SAEnum, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, new_uuid
from app.models.enums import ProjectStatus, RunStatus, TaskStatus


class ResearchProject(Base, TimestampMixin):
    __tablename__ = "research_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ProjectStatus] = mapped_column(
        SAEnum(ProjectStatus, values_callable=lambda obj: [e.value for e in obj]), nullable=False, default=ProjectStatus.ACTIVE
    )

    owner: Mapped["User"] = relationship(back_populates="projects")  # noqa: F821
    runs: Mapped[list["ResearchRun"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ResearchRun(Base, TimestampMixin):
    """A single execution of a research project (query → report)."""

    __tablename__ = "research_runs"
    __table_args__ = (
        Index("ix_runs_project_status", "project_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    query: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[RunStatus] = mapped_column(
        SAEnum(RunStatus, values_callable=lambda obj: [e.value for e in obj]), nullable=False, default=RunStatus.PENDING
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    # LangGraph checkpoint / trace references
    langgraph_thread_id: Mapped[str | None] = mapped_column(String(255), index=True)
    langsmith_trace_id: Mapped[str | None] = mapped_column(String(255))

    project: Mapped["ResearchProject"] = relationship(back_populates="runs")
    tasks: Mapped[list["ResearchTask"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    sources: Mapped[list["Source"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    claims: Mapped[list["Claim"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    report: Mapped["Report | None"] = relationship(
        back_populates="run", cascade="all, delete-orphan", uselist=False
    )
    agent_events: Mapped[list["AgentEvent"]] = relationship(  # noqa: F821
        back_populates="run", cascade="all, delete-orphan"
    )


class ResearchTask(Base, TimestampMixin):
    """A single sub-task produced by the Planner Agent."""

    __tablename__ = "research_tasks"
    __table_args__ = (
        Index("ix_tasks_run_status", "run_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_index: Mapped[int] = mapped_column(nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[TaskStatus] = mapped_column(
        SAEnum(TaskStatus, values_callable=lambda obj: [e.value for e in obj]), nullable=False, default=TaskStatus.PENDING
    )
    # JSON-encoded list of task_ids this task depends on
    dependencies: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)

    run: Mapped["ResearchRun"] = relationship(back_populates="tasks")
