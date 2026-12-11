"""
Schemas for the Retrieval Pipeline.
"""
from typing import Any, Optional
from pydantic import BaseModel, Field


class VectorMetadata(BaseModel):
    """Metadata payload stored alongside every vector in Qdrant."""
    research_id: str
    document_id: str
    source_id: str
    chunk_id: str
    page_number: Optional[int] = None
    source_type: str = "web"
    published_at: Optional[str] = None
    # Ensure text is stored in payload so we can retrieve the actual content
    text: str


class SearchResult(BaseModel):
    """Result returned by semantic search."""
    chunk_id: str
    text: str
    score: float
    metadata: VectorMetadata
