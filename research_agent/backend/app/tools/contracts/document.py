"""
Document tool contracts:
  fetch_webpage, read_pdf, extract_document, search_documents
"""
from __future__ import annotations

from pydantic import BaseModel, Field


# ── fetch_webpage ─────────────────────────────────────────────────────────────

class FetchWebpageInput(BaseModel):
    url: str = Field(..., description="URL of the webpage to fetch.")
    max_chars: int = Field(default=50_000, description="Truncate extracted text to this limit.")
    extract_links: bool = Field(default=False)


class FetchWebpageOutput(BaseModel):
    url: str
    title: str | None
    text: str                        # Clean extracted text (HTML stripped)
    links: list[str] = Field(default_factory=list)
    word_count: int = 0
    fetch_status: int | None = None  # HTTP status code


# ── read_pdf ──────────────────────────────────────────────────────────────────

class ReadPdfInput(BaseModel):
    url: str | None = Field(default=None, description="URL to download the PDF from.")
    file_path: str | None = Field(default=None, description="Local path to the PDF file.")
    max_pages: int = Field(default=50)
    extract_tables: bool = Field(default=False)


class PdfPage(BaseModel):
    page_number: int
    text: str


class ReadPdfOutput(BaseModel):
    source: str
    pages: list[PdfPage]
    total_pages: int
    full_text: str                   # Concatenation of all pages
    metadata: dict = Field(default_factory=dict)


# ── extract_document ──────────────────────────────────────────────────────────

class ExtractDocumentInput(BaseModel):
    url: str
    source_type: str = Field(
        default="auto",
        description="'web', 'pdf', or 'auto' for automatic detection.",
    )
    chunk_size: int = Field(default=1000, description="Characters per chunk.")
    chunk_overlap: int = Field(default=100)


class DocumentChunk(BaseModel):
    chunk_index: int
    text: str
    metadata: dict = Field(default_factory=dict)


class ExtractDocumentOutput(BaseModel):
    url: str
    source_type: str
    chunks: list[DocumentChunk]
    total_chunks: int
    total_characters: int


# ── search_documents ──────────────────────────────────────────────────────────

class SearchDocumentsInput(BaseModel):
    query: str = Field(..., description="Semantic search query.")
    collection: str = Field(default="research_chunks")
    top_k: int = Field(default=10, ge=1, le=100)
    score_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    filter_run_id: str | None = Field(
        default=None,
        description="Restrict search to chunks from a specific research run.",
    )


class DocumentSearchResult(BaseModel):
    chunk_id: str
    text: str
    score: float
    source_url: str | None = None
    source_title: str | None = None
    chunk_index: int | None = None
    metadata: dict = Field(default_factory=dict)


class SearchDocumentsOutput(BaseModel):
    query: str
    results: list[DocumentSearchResult]
    total_returned: int
