"""
Evidence & citation tool contracts:
  retrieve_evidence, get_source_metadata,
  resolve_citation, validate_citation
"""
from __future__ import annotations

from pydantic import BaseModel, Field


# ── retrieve_evidence ─────────────────────────────────────────────────────────

class RetrieveEvidenceInput(BaseModel):
    claim_text: str = Field(..., description="The claim to find supporting evidence for.")
    run_id: str = Field(..., description="Restrict search to this research run's documents.")
    top_k: int = Field(default=5)
    min_score: float = Field(default=0.6)


class EvidenceItem(BaseModel):
    chunk_id: str
    text: str
    score: float
    source_url: str
    source_title: str | None = None
    supports_claim: bool = True      # True = supports, False = contradicts


class RetrieveEvidenceOutput(BaseModel):
    claim_text: str
    evidence: list[EvidenceItem]
    total_found: int


# ── get_source_metadata ───────────────────────────────────────────────────────

class GetSourceMetadataInput(BaseModel):
    url: str = Field(..., description="URL of the source to look up.")


class SourceMetadata(BaseModel):
    url: str
    title: str | None = None
    author: str | None = None
    published_date: str | None = None
    domain: str | None = None
    content_type: str | None = None  # "article", "blog", "academic", "news"
    language: str | None = None
    word_count: int | None = None
    reliability_indicators: dict = Field(default_factory=dict)


class GetSourceMetadataOutput(BaseModel):
    metadata: SourceMetadata


# ── resolve_citation ──────────────────────────────────────────────────────────

class ResolveCitationInput(BaseModel):
    raw_citation: str = Field(
        ..., description="Raw citation text, e.g. 'Smith et al. (2023) showed that...'"
    )
    style: str = Field(
        default="apa",
        description="Citation style for formatting: 'apa', 'mla', 'chicago'.",
    )


class ResolvedCitation(BaseModel):
    raw: str
    formatted: str                   # Formatted according to requested style
    url: str | None = None
    doi: str | None = None
    title: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    source_found: bool = False


class ResolveCitationOutput(BaseModel):
    citation: ResolvedCitation


# ── validate_citation ─────────────────────────────────────────────────────────

class ValidateCitationInput(BaseModel):
    claim_text: str = Field(..., description="The claim being cited.")
    citation_url: str = Field(..., description="The URL of the cited source.")
    citation_text: str | None = Field(
        default=None,
        description="The exact quoted passage from the source (if available).",
    )


class CitationValidationOutput(BaseModel):
    claim_text: str
    citation_url: str
    is_valid: bool
    confidence: float              # 0–1
    reasoning: str | None = None
    # Does the source text actually contain the cited information?
    source_supports_claim: bool = False
    issues: list[str] = Field(default_factory=list)
