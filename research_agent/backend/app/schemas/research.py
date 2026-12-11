"""
Research project, run, and task Pydantic schemas.
"""
from app.models.enums import ProjectStatus, RunStatus, TaskStatus, HumanReviewDecision
from app.schemas.base import AppSchema, TimestampSchema


class ResearchApprovalRequest(AppSchema):
    notes: str | None = None


class ResearchRevisionRequest(AppSchema):
    decision: HumanReviewDecision
    notes: str
    new_scope_query: str | None = None


# --- ResearchProject ---
class ResearchProjectCreate(AppSchema):
    title: str
    description: str | None = None


class ResearchProjectUpdate(AppSchema):
    title: str | None = None
    description: str | None = None
    status: ProjectStatus | None = None


class ResearchProjectResponse(TimestampSchema):
    id: str
    owner_id: str
    title: str
    description: str | None
    status: ProjectStatus


# --- ResearchRun ---
class ResearchRunCreate(AppSchema):
    query: str


class ResearchRunResponse(TimestampSchema):
    id: str
    project_id: str
    query: str
    status: RunStatus
    error_message: str | None
    langgraph_thread_id: str | None
    langsmith_trace_id: str | None


# --- ResearchTask ---
class ResearchTaskResponse(TimestampSchema):
    id: str
    run_id: str
    task_index: int
    description: str
    status: TaskStatus
    dependencies: str | None
    error_message: str | None
