"""
Report, ReportSection, and Citation Pydantic schemas.
"""
from app.models.enums import ReportStatus
from app.schemas.base import AppSchema, TimestampSchema


class ReportResponse(TimestampSchema):
    id: str
    run_id: str
    title: str | None
    executive_summary: str | None
    status: ReportStatus
    reviewer_notes: str | None


class ReportSectionResponse(TimestampSchema):
    id: str
    report_id: str
    section_key: str
    title: str
    content: str
    section_order: int


class CitationResponse(TimestampSchema):
    id: str
    report_id: str
    claim_id: str
    source_id: str
    formatted_citation: str | None


class ReportApproveRequest(AppSchema):
    notes: str | None = None


class ReportRejectRequest(AppSchema):
    notes: str
