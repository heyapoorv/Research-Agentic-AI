"""
Core schemas for Document Processing.

Ensures strict provenance tracking:
Document -> Page -> Cleaned Text -> Chunk
"""
from typing import Any, Optional
from pydantic import BaseModel, Field


class DocumentMetadata(BaseModel):
    title: Optional[str] = None
    author: Optional[str] = None
    creation_date: Optional[str] = None
    page_count: Optional[int] = None
    source_type: str  # "pdf", "web", "text"


class DocumentPage(BaseModel):
    page_number: int
    text: str
    character_count: int


class DocumentChunk(BaseModel):
    document_id: str
    source_id: str                   # Original URL or file path
    chunk_index: int
    page_number: Optional[int]       # None for non-paginated (web) docs
    text: str
    start_char_offset: int
    end_char_offset: int
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProcessedDocument(BaseModel):
    """Result of a full document extraction."""
    document_id: str                 # SHA-256 content hash
    source_id: str
    metadata: DocumentMetadata
    chunks: list[DocumentChunk]
    total_characters: int
