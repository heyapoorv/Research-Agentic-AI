"""
Local adapter: concrete implementations of all 10 tools.

These run in-process and do not require MCP servers.
They are the ground truth during development and testing.

Each implementation is designed so that:
  1. It can be replaced by an MCP-backed implementation without changing agent code.
  2. It uses only the tool's typed input/output contracts.
  3. The agent never knows which backend is active.

Production replacements (Phase 6, 7, 8) will:
  - Swap LocalSearchTool → MCPSearchTool (routes through search MCP server)
  - Swap LocalFetchWebpageTool → MCPFetchTool
  - etc.
"""
from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse

import structlog
from pydantic import BaseModel

from app.tools.base import BaseTool
from app.tools.contracts.document import (
    DocumentChunk,
    DocumentSearchResult,
    ExtractDocumentInput,
    ExtractDocumentOutput,
    FetchWebpageInput,
    FetchWebpageOutput,
    PdfPage,
    ReadPdfInput,
    ReadPdfOutput,
    SearchDocumentsInput,
    SearchDocumentsOutput,
)
from app.tools.contracts.evidence import (
    CitationValidationOutput,
    EvidenceItem,
    GetSourceMetadataInput,
    GetSourceMetadataOutput,
    ResolveCitationInput,
    ResolveCitationOutput,
    ResolvedCitation,
    RetrieveEvidenceInput,
    RetrieveEvidenceOutput,
    SourceMetadata,
    ValidateCitationInput,
)
from app.tools.contracts.search import (
    NewsArticle,
    SearchNewsInput,
    SearchNewsOutput,
    SearchResult,
    SearchWebInput,
    SearchWebOutput,
)
from app.tools.schemas import (
    PermissionScope,
    RetryPolicy,
    RiskLevel,
    ToolMetadata,
    ToolResult,
    ToolStatus,
)

logger = structlog.get_logger(__name__)


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc
    except Exception:
        return ""


# ── search_web ────────────────────────────────────────────────────────────────

class LocalSearchWebTool(BaseTool):
    """
    Local stub for web search.
    Returns deterministic mock results for development.
    Phase 6 replaces with MCP search server.
    """

    metadata = ToolMetadata(
        name="search_web",
        display_name="Web Search",
        description=(
            "Search the web for information about a topic. "
            "Returns a list of relevant URLs, titles, and snippets."
        ),
        backend="local",
        required_permissions=[PermissionScope.SEARCH_WEB],
        risk_level=RiskLevel.MEDIUM,
        timeout_seconds=15.0,
        retry_policy=RetryPolicy(max_attempts=3),
        input_schema=SearchWebInput.model_json_schema(),
        tags=["search", "web"],
    )

    async def execute(self, input_data: SearchWebInput) -> ToolResult:  # type: ignore[override]
        # Stub: generates plausible-looking results from the query
        query = input_data.query
        stub_results = [
            SearchResult(
                url=f"https://example.com/article-{i}",
                title=f"Research Article {i}: {query[:40]}",
                snippet=f"This article discusses {query} with findings from multiple studies...",
                domain="example.com",
                relevance_score=round(0.95 - i * 0.05, 2),
            )
            for i in range(min(input_data.num_results, 3))
        ]
        output = SearchWebOutput(
            query=query,
            results=stub_results,
            total_results_estimate=1000,
            provider="local_stub",
        )
        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=output.model_dump(),
        )


# ── search_news ───────────────────────────────────────────────────────────────

class LocalSearchNewsTool(BaseTool):
    """Local stub for news search. Phase 6 → MCP news server."""

    metadata = ToolMetadata(
        name="search_news",
        display_name="News Search",
        description="Search recent news articles about a topic.",
        backend="local",
        required_permissions=[PermissionScope.SEARCH_WEB],
        risk_level=RiskLevel.MEDIUM,
        timeout_seconds=15.0,
        input_schema=SearchNewsInput.model_json_schema(),
        tags=["search", "news"],
    )

    async def execute(self, input_data: SearchNewsInput) -> ToolResult:  # type: ignore[override]
        query = input_data.query
        articles = [
            NewsArticle(
                url=f"https://news.example.com/story-{i}",
                title=f"Breaking: {query[:50]} — Latest Developments",
                snippet=f"Experts weigh in on {query}. New data suggests significant impact...",
                source_name="Example News",
                published_at="2026-09-01",
            )
            for i in range(min(input_data.num_results, 3))
        ]
        output = SearchNewsOutput(
            query=query, articles=articles, provider="local_stub"
        )
        return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())


# ── fetch_webpage ─────────────────────────────────────────────────────────────

class LocalFetchWebpageTool(BaseTool):
    """
    Local fetch using httpx.
    Phase 6 → MCP fetch server with JS rendering and anti-bot measures.
    """

    metadata = ToolMetadata(
        name="fetch_webpage",
        display_name="Fetch Webpage",
        description="Fetch the text content of a web page at a given URL.",
        backend="local",
        required_permissions=[PermissionScope.READ_WEB],
        risk_level=RiskLevel.MEDIUM,
        timeout_seconds=20.0,
        retry_policy=RetryPolicy(max_attempts=2),
        input_schema=FetchWebpageInput.model_json_schema(),
        tags=["fetch", "web"],
    )

    async def execute(self, input_data: FetchWebpageInput) -> ToolResult:  # type: ignore[override]
        try:
            import httpx
            from html.parser import HTMLParser

            class _TextExtractor(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self._parts: list[str] = []
                    self._skip = False

                def handle_starttag(self, tag, attrs):
                    if tag in {"script", "style", "head"}:
                        self._skip = True

                def handle_endtag(self, tag):
                    if tag in {"script", "style", "head"}:
                        self._skip = False

                def handle_data(self, data):
                    if not self._skip:
                        stripped = data.strip()
                        if stripped:
                            self._parts.append(stripped)

                def get_text(self) -> str:
                    return " ".join(self._parts)

            from app.core.security import validate_url_ssrf
            if not validate_url_ssrf(input_data.url):
                return ToolResult(tool_name=self.name, status=ToolStatus.FAILED, error=f"Invalid or restricted URL: {input_data.url}")

            async def ssrf_request_hook(request):
                if not validate_url_ssrf(str(request.url)):
                    raise Exception(f"SSRF blocked: Redirect to invalid URL {request.url}")

            async with httpx.AsyncClient(
                timeout=getattr(input_data.__class__.__fields__.get("timeout"), "default", 20),
                event_hooks={"request": [ssrf_request_hook]}
            ) as client:
                resp = await client.get(input_data.url, follow_redirects=True, timeout=18.0)

            parser = _TextExtractor()
            parser.feed(resp.text)
            text = parser.get_text()[: input_data.max_chars]

            # Extract title
            title_match = re.search(r"<title[^>]*>(.*?)</title>", resp.text, re.IGNORECASE | re.DOTALL)
            title = title_match.group(1).strip() if title_match else None

            output = FetchWebpageOutput(
                url=input_data.url,
                title=title,
                text=text,
                word_count=len(text.split()),
                fetch_status=resp.status_code,
            )
            return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())
        except Exception as exc:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.FAILED,
                error=f"Failed to fetch {input_data.url}: {exc}",
            )


# ── read_pdf ──────────────────────────────────────────────────────────────────

class LocalReadPdfTool(BaseTool):
    """Local PDF extraction using pypdf (optional). Stub if unavailable."""

    metadata = ToolMetadata(
        name="read_pdf",
        display_name="Read PDF",
        description="Download and extract text content from a PDF file.",
        backend="local",
        required_permissions=[PermissionScope.READ_DOCUMENTS],
        risk_level=RiskLevel.MEDIUM,
        timeout_seconds=30.0,
        input_schema=ReadPdfInput.model_json_schema(),
        tags=["document", "pdf"],
    )

    async def execute(self, input_data: ReadPdfInput) -> ToolResult:  # type: ignore[override]
        source = input_data.url or input_data.file_path or "unknown"
        try:
            import pypdf  # optional dependency
            import io
            import httpx

            if input_data.url:
                from app.core.security import validate_url_ssrf
                if not validate_url_ssrf(input_data.url):
                    return ToolResult(tool_name=self.name, status=ToolStatus.FAILED, error=f"Invalid or restricted URL: {input_data.url}")
                    
                async def ssrf_request_hook(request):
                    if not validate_url_ssrf(str(request.url)):
                        raise Exception(f"SSRF blocked: Redirect to invalid URL {request.url}")

                MAX_SIZE = 20 * 1024 * 1024  # 20MB
                pdf_bytes = io.BytesIO()
                bytes_downloaded = 0
                async with httpx.AsyncClient(
                    timeout=25.0,
                    event_hooks={"request": [ssrf_request_hook]}
                ) as client:
                    async with client.stream("GET", input_data.url, follow_redirects=True) as resp:
                        resp.raise_for_status()
                        async for chunk in resp.aiter_bytes(chunk_size=8192):
                            bytes_downloaded += len(chunk)
                            if bytes_downloaded > MAX_SIZE:
                                raise Exception(f"File exceeds maximum size of 20MB")
                            pdf_bytes.write(chunk)
                pdf_bytes.seek(0)
            else:
                pdf_bytes = open(input_data.file_path, "rb")  # type: ignore

            reader = pypdf.PdfReader(pdf_bytes)
            pages = []
            for i, page in enumerate(reader.pages[: input_data.max_pages]):
                text = page.extract_text() or ""
                pages.append(PdfPage(page_number=i + 1, text=text))

            full_text = "\n\n".join(p.text for p in pages)
            output = ReadPdfOutput(
                source=source,
                pages=pages,
                total_pages=len(reader.pages),
                full_text=full_text,
                metadata=dict(reader.metadata or {}),
            )
            return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())
        except ImportError:
            # pypdf not installed — return stub
            output = ReadPdfOutput(
                source=source,
                pages=[PdfPage(page_number=1, text="[PDF extraction requires pypdf package]")],
                total_pages=1,
                full_text="[PDF extraction not available in local stub]",
            )
            return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())
        except Exception as exc:
            return ToolResult(tool_name=self.name, status=ToolStatus.FAILED, error=str(exc))


# ── extract_document ──────────────────────────────────────────────────────────

class LocalExtractDocumentTool(BaseTool):
    """Routes to fetch_webpage or read_pdf based on content type, then chunks."""

    metadata = ToolMetadata(
        name="extract_document",
        display_name="Extract Document",
        description=(
            "Fetch a document (webpage or PDF) and split it into chunks "
            "ready for embedding and indexing."
        ),
        backend="local",
        required_permissions=[PermissionScope.READ_DOCUMENTS],
        risk_level=RiskLevel.MEDIUM,
        timeout_seconds=45.0,
        input_schema=ExtractDocumentInput.model_json_schema(),
        tags=["document", "extract", "chunk"],
    )

    async def execute(self, input_data: ExtractDocumentInput) -> ToolResult:  # type: ignore[override]
        url = input_data.url
        is_pdf = url.lower().endswith(".pdf") or input_data.source_type == "pdf"

        # Reuse existing tools
        if is_pdf:
            tool = LocalReadPdfTool()
            sub_result = await tool.execute(ReadPdfInput(url=url))
            if sub_result.status != ToolStatus.SUCCESS:
                return sub_result
            text = sub_result.data["full_text"]
            source_type = "pdf"
        else:
            tool = LocalFetchWebpageTool()
            sub_result = await tool.execute(FetchWebpageInput(url=url))
            if sub_result.status != ToolStatus.SUCCESS:
                return sub_result
            text = sub_result.data["text"]
            source_type = "web"

        # Chunk the text
        size = input_data.chunk_size
        overlap = input_data.chunk_overlap
        chunks = []
        start = 0
        idx = 0
        while start < len(text):
            end = start + size
            chunk_text = text[start:end]
            chunks.append(DocumentChunk(
                chunk_index=idx,
                text=chunk_text,
                metadata={"url": url, "start_char": start},
            ))
            start += size - overlap
            idx += 1

        output = ExtractDocumentOutput(
            url=url,
            source_type=source_type,
            chunks=chunks,
            total_chunks=len(chunks),
            total_characters=len(text),
        )
        return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())


# ── search_documents ──────────────────────────────────────────────────────────

class LocalSearchDocumentsTool(BaseTool):
    """
    Local stub for semantic document search.
    Phase 8 replaces with real Qdrant vector search.
    """

    metadata = ToolMetadata(
        name="search_documents",
        display_name="Search Documents",
        description=(
            "Perform semantic similarity search across all indexed document chunks "
            "collected during the research run."
        ),
        backend="local",
        required_permissions=[PermissionScope.SEARCH_DOCUMENTS],
        risk_level=RiskLevel.LOW,
        timeout_seconds=10.0,
        input_schema=SearchDocumentsInput.model_json_schema(),
        tags=["search", "vector", "qdrant"],
    )

    async def execute(self, input_data: SearchDocumentsInput) -> ToolResult:  # type: ignore[override]
        stub_results = [
            DocumentSearchResult(
                chunk_id=f"chunk-{i}",
                text=f"Relevant passage {i} about: {input_data.query[:60]}...",
                score=round(0.92 - i * 0.05, 3),
                source_url=f"https://example.com/source-{i}",
                source_title=f"Source Document {i}",
                chunk_index=i,
            )
            for i in range(min(input_data.top_k, 3))
        ]
        output = SearchDocumentsOutput(
            query=input_data.query,
            results=stub_results,
            total_returned=len(stub_results),
        )
        return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())


# ── retrieve_evidence ─────────────────────────────────────────────────────────

class LocalRetrieveEvidenceTool(BaseTool):
    """Local stub for evidence retrieval. Phase 8 → Qdrant."""

    metadata = ToolMetadata(
        name="retrieve_evidence",
        display_name="Retrieve Evidence",
        description=(
            "Find evidence passages that support or contradict a specific claim, "
            "using semantic search over the run's indexed documents."
        ),
        backend="local",
        required_permissions=[PermissionScope.RETRIEVE_EVIDENCE],
        risk_level=RiskLevel.LOW,
        timeout_seconds=10.0,
        input_schema=RetrieveEvidenceInput.model_json_schema(),
        tags=["evidence", "rag"],
    )

    async def execute(self, input_data: RetrieveEvidenceInput) -> ToolResult:  # type: ignore[override]
        items = [
            EvidenceItem(
                chunk_id=f"ev-{i}",
                text=f"Evidence passage {i} supporting: {input_data.claim_text[:60]}",
                score=round(0.88 - i * 0.06, 3),
                source_url=f"https://example.com/source-{i}",
                source_title=f"Supporting Source {i}",
                supports_claim=True,
            )
            for i in range(min(input_data.top_k, 2))
        ]
        output = RetrieveEvidenceOutput(
            claim_text=input_data.claim_text,
            evidence=items,
            total_found=len(items),
        )
        return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())


# ── get_source_metadata ───────────────────────────────────────────────────────

class LocalGetSourceMetadataTool(BaseTool):
    """Fetches basic metadata about a URL."""

    metadata = ToolMetadata(
        name="get_source_metadata",
        display_name="Get Source Metadata",
        description="Retrieve title, author, publication date and domain info for a given URL.",
        backend="local",
        required_permissions=[PermissionScope.READ_WEB],
        risk_level=RiskLevel.LOW,
        timeout_seconds=10.0,
        input_schema=GetSourceMetadataInput.model_json_schema(),
        tags=["metadata", "source"],
    )

    async def execute(self, input_data: GetSourceMetadataInput) -> ToolResult:  # type: ignore[override]
        domain = _domain(input_data.url)
        meta = SourceMetadata(
            url=input_data.url,
            domain=domain,
            title="Sample Article Title",
            content_type="article",
            language="en",
        )
        output = GetSourceMetadataOutput(metadata=meta)
        return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())


# ── resolve_citation ──────────────────────────────────────────────────────────

class LocalResolveCitationTool(BaseTool):
    """Stub citation resolver. Phase 7 → DOI/CrossRef lookup."""

    metadata = ToolMetadata(
        name="resolve_citation",
        display_name="Resolve Citation",
        description="Parse a raw citation string and resolve it to a URL, DOI, or formatted reference.",
        backend="local",
        required_permissions=[PermissionScope.RESOLVE_CITATION],
        risk_level=RiskLevel.LOW,
        timeout_seconds=10.0,
        input_schema=ResolveCitationInput.model_json_schema(),
        tags=["citation", "reference"],
    )

    async def execute(self, input_data: ResolveCitationInput) -> ToolResult:  # type: ignore[override]
        citation = ResolvedCitation(
            raw=input_data.raw_citation,
            formatted=f"[{input_data.style.upper()}] {input_data.raw_citation}",
            source_found=False,
        )
        output = ResolveCitationOutput(citation=citation)
        return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())


# ── validate_citation ─────────────────────────────────────────────────────────

class LocalValidateCitationTool(BaseTool):
    """Stub citation validator. Phase 13 → LLM-based verification."""

    metadata = ToolMetadata(
        name="validate_citation",
        display_name="Validate Citation",
        description=(
            "Check whether a cited source actually supports the claim being made. "
            "Returns confidence score and reasoning."
        ),
        backend="local",
        required_permissions=[PermissionScope.RESOLVE_CITATION],
        risk_level=RiskLevel.LOW,
        timeout_seconds=15.0,
        input_schema=ValidateCitationInput.model_json_schema(),
        tags=["citation", "validation", "verification"],
    )

    async def execute(self, input_data: ValidateCitationInput) -> ToolResult:  # type: ignore[override]
        output = CitationValidationOutput(
            claim_text=input_data.claim_text,
            citation_url=input_data.citation_url,
            is_valid=True,
            confidence=0.5,
            reasoning="Local stub: validation not yet implemented.",
            source_supports_claim=True,
        )
        return ToolResult(tool_name=self.name, status=ToolStatus.SUCCESS, data=output.model_dump())


# ── Registry of all local tools ───────────────────────────────────────────────

ALL_LOCAL_TOOLS: list[BaseTool] = [
    LocalSearchWebTool(),
    LocalSearchNewsTool(),
    LocalFetchWebpageTool(),
    LocalReadPdfTool(),
    LocalExtractDocumentTool(),
    LocalSearchDocumentsTool(),
    LocalRetrieveEvidenceTool(),
    LocalGetSourceMetadataTool(),
    LocalResolveCitationTool(),
    LocalValidateCitationTool(),
]
