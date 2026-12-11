"""
Web Document Processor using httpx and html.parser.
"""
import re
from html.parser import HTMLParser

import httpx
import structlog

from schemas import (
    DocumentMetadata,
    ProcessedDocument,
)
from providers.base import DocumentProcessor
from providers.ssrf import validate_url_ssrf

logger = structlog.get_logger(__name__)


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._parts: list[str] = []
        self._skip = False
        self.title: str | None = None
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "head", "nav", "footer", "iframe", "noscript"}:
            self._skip = True
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in {"script", "style", "head", "nav", "footer", "iframe", "noscript"}:
            self._skip = False
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title = data.strip()
            
        if not self._skip:
            stripped = data.strip()
            if stripped:
                self._parts.append(stripped)

    def get_text(self) -> str:
        # Join with double newlines for paragraph separation
        return "\n\n".join(self._parts)


class WebProcessor(DocumentProcessor):

    async def fetch_webpage(self, url: str) -> str:
        if not validate_url_ssrf(url):
            raise ValueError(f"Blocked potentially unsafe URL: {url}")

        async def _ssrf_hook(request: httpx.Request) -> None:
            if not validate_url_ssrf(str(request.url)):
                raise ValueError(f"SSRF blocked redirect to unsafe URL: {request.url}")

        async with httpx.AsyncClient(
            follow_redirects=True,
            event_hooks={"request": [_ssrf_hook]},
        ) as client:
            resp = await client.get(url, timeout=15.0)
            resp.raise_for_status()
            return resp.text

    def process_html(
        self,
        html_content: str,
        source_url: str,
        chunk_size: int = 1000,
        chunk_overlap: int = 100,
    ) -> ProcessedDocument:
        """Parse HTML, extract text, and chunk it."""
        parser = _TextExtractor()
        parser.feed(html_content)
        text = parser.get_text()

        content_bytes = text.encode("utf-8")
        doc_id = self.compute_hash(content_bytes)
        logger.info("process_html_start", source_url=source_url, doc_id=doc_id)
        
        metadata = DocumentMetadata(
            title=parser.title,
            source_type="web",
        )

        chunks = self.chunk_text(
            text=text,
            document_id=doc_id,
            source_id=source_url,
            page_number=None,  # Web pages aren't paginated
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

        logger.info("process_html_end", doc_id=doc_id, chunks=len(chunks))
        
        return ProcessedDocument(
            document_id=doc_id,
            source_id=source_url,
            metadata=metadata,
            chunks=chunks,
            total_characters=len(text),
        )
