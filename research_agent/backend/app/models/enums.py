"""
Domain enums used across all models.
Centralising enums here prevents circular imports.
"""
import enum


class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"
    RESEARCHER = "RESEARCHER"
    USER = "USER"


class ProjectStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


class RunStatus(str, enum.Enum):
    PENDING = "pending"
    PLANNING = "planning"
    RESEARCHING = "researching"
    VERIFYING = "verifying"
    SYNTHESIZING = "synthesizing"
    REPORTING = "reporting"
    AWAITING_REVIEW = "awaiting_review"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class SourceType(str, enum.Enum):
    WEB = "web"
    PDF = "pdf"
    DOCUMENT = "document"
    API = "api"


class SourceReliability(str, enum.Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


class ClaimStatus(str, enum.Enum):
    EXTRACTED = "extracted"
    VERIFIED = "verified"
    CONTRADICTED = "contradicted"
    UNVERIFIABLE = "unverifiable"


class VerificationStatus(str, enum.Enum):
    CONFIRMED = "confirmed"
    CONTRADICTED = "contradicted"
    UNCERTAIN = "uncertain"


class ReportStatus(str, enum.Enum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    REVISED = "revised"


class HumanReviewDecision(str, enum.Enum):
    APPROVE = "approve"
    REJECT = "reject"
    ADDITIONAL_RESEARCH = "additional_research"
    REVISE = "revise"
    MODIFY_SCOPE = "modify_scope"


class AgentEventType(str, enum.Enum):
    STARTED = "started"
    TOOL_CALL = "tool_call"
    LLM_CALL = "llm_call"
    STATE_TRANSITION = "state_transition"
    HUMAN_INTERVENTION = "human_intervention"
    ERROR = "error"
    COMPLETED = "completed"


class ToolCallStatus(str, enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    RETRIED = "retried"
