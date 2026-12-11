"""
models/__init__.py — re-exports every model so Alembic can discover them.
Import ALL models here; the order matters for FK resolution.
"""
from app.models.enums import (  # noqa: F401
    AgentEventType,
    ClaimStatus,
    ProjectStatus,
    ReportStatus,
    RunStatus,
    SourceReliability,
    SourceType,
    TaskStatus,
    ToolCallStatus,
    UserRole,
    VerificationStatus,
)
from app.models.user import User  # noqa: F401
from app.models.research import ResearchProject, ResearchRun, ResearchTask  # noqa: F401
from app.models.sources import Source, Document, DocumentChunk  # noqa: F401
from app.models.claims import Claim, Evidence, ClaimEvidence, Verification, Contradiction  # noqa: F401
from app.models.reports import Report, ReportSection, Citation  # noqa: F401
from app.models.observability import AgentEvent, ToolCall, AuditLog  # noqa: F401

__all__ = [
    "User",
    "ResearchProject",
    "ResearchRun",
    "ResearchTask",
    "Source",
    "Document",
    "DocumentChunk",
    "Claim",
    "Evidence",
    "ClaimEvidence",
    "Verification",
    "Contradiction",
    "Report",
    "ReportSection",
    "Citation",
    "AgentEvent",
    "ToolCall",
    "AuditLog",
]
