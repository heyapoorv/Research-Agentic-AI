"""
contracts/__init__.py — re-export all tool contracts for clean imports.
"""
from app.tools.contracts.search import (  # noqa: F401
    SearchWebInput, SearchWebOutput, SearchResult,
    SearchNewsInput, SearchNewsOutput, NewsArticle,
)
from app.tools.contracts.document import (  # noqa: F401
    FetchWebpageInput, FetchWebpageOutput,
    ReadPdfInput, ReadPdfOutput, PdfPage,
    ExtractDocumentInput, ExtractDocumentOutput, DocumentChunk,
    SearchDocumentsInput, SearchDocumentsOutput, DocumentSearchResult,
)
from app.tools.contracts.evidence import (  # noqa: F401
    RetrieveEvidenceInput, RetrieveEvidenceOutput, EvidenceItem,
    GetSourceMetadataInput, GetSourceMetadataOutput, SourceMetadata,
    ResolveCitationInput, ResolveCitationOutput, ResolvedCitation,
    ValidateCitationInput, CitationValidationOutput,
)
