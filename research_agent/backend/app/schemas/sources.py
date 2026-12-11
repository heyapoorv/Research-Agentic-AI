"""
Source and document Pydantic schemas.
"""
from app.models.enums import SourceReliability, SourceType
from app.schemas.base import AppSchema, TimestampSchema


class SourceResponse(TimestampSchema):
    id: str
    run_id: str
    url: str
    title: str | None
    source_type: SourceType
    reliability: SourceReliability
    domain: str | None
    relevance_score: float | None


class DocumentChunkResponse(TimestampSchema):
    id: str
    document_id: str
    qdrant_point_id: str
    chunk_index: int
    text: str
