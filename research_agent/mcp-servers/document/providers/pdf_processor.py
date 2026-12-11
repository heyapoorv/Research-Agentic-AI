"""
PDF Processor using PyMuPDF (fitz).
"""
import io
import asyncio
from typing import Any, AsyncIterator

import httpx
import fitz  # PyMuPDF
import structlog

from schemas import (
    DocumentChunk,
    DocumentMetadata,
    DocumentPage,
    ProcessedDocument,
)
from providers.base import DocumentProcessor
from providers.ssrf import validate_url_ssrf

logger = structlog.get_logger(__name__)


class PdfProcessor(DocumentProcessor):

    MAX_PDF_BYTES = 20 * 1024 * 1024  # 20 MB

    async def download_pdf(self, url: str) -> bytes:
        """Download a PDF into memory with SSRF and size guards."""
        if not validate_url_ssrf(url):
            raise ValueError(f"Blocked potentially unsafe URL: {url}")

        async def _ssrf_hook(request: httpx.Request) -> None:
            if not validate_url_ssrf(str(request.url)):
                raise ValueError(f"SSRF blocked redirect to unsafe URL: {request.url}")

        async with httpx.AsyncClient(
            follow_redirects=True,
            event_hooks={"request": [_ssrf_hook]},
        ) as client:
            async with client.stream("GET", url, timeout=30.0) as resp:
                resp.raise_for_status()
                buf = io.BytesIO()
                total = 0
                async for chunk in resp.aiter_bytes(chunk_size=8192):
                    total += len(chunk)
                    if total > self.MAX_PDF_BYTES:
                        raise ValueError("PDF exceeds maximum allowed size of 20MB")
                    buf.write(chunk)
                return buf.getvalue()

    def process_pdf_bytes(
        self,
        pdf_bytes: bytes,
        source_id: str,
        chunk_size: int = 1000,
        chunk_overlap: int = 100,
    ) -> ProcessedDocument:
        """
        Process a PDF entirely in memory.
        Uses incremental page extraction to build chunks.
        """
        doc_id = self.compute_hash(pdf_bytes)
        logger.info("process_pdf_start", source_id=source_id, doc_id=doc_id)

        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        except Exception as exc:
            raise ValueError(f"Failed to open PDF: {exc}") from exc

        try:
            meta = doc.metadata or {}
            metadata = DocumentMetadata(
                title=meta.get("title"),
                author=meta.get("author"),
                creation_date=meta.get("creationDate"),
                page_count=len(doc),
                source_type="pdf",
            )

            all_chunks = []
            total_chars = 0
            
            # Incremental page-by-page processing
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text("text") or ""
                if not text.strip():
                    continue

                total_chars += len(text)
                page_chunks = self.chunk_text(
                    text=text,
                    document_id=doc_id,
                    source_id=source_id,
                    page_number=page_num + 1,  # 1-indexed
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                    metadata={"fitz_page": page_num},
                )
                
                # Offset chunk index by what we already have
                current_count = len(all_chunks)
                for i, c in enumerate(page_chunks):
                    c.chunk_index = current_count + i
                
                all_chunks.extend(page_chunks)

            logger.info("process_pdf_end", doc_id=doc_id, pages=len(doc), chunks=len(all_chunks))
            return ProcessedDocument(
                document_id=doc_id,
                source_id=source_id,
                metadata=metadata,
                chunks=all_chunks,
                total_characters=total_chars,
            )
        finally:
            doc.close()

    def get_page_text(self, pdf_bytes: bytes, page_number: int) -> str:
        """Extract text from a specific page (1-indexed)."""
        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            if page_number < 1 or page_number > len(doc):
                raise ValueError(f"Page {page_number} out of range (1-{len(doc)})")
            page = doc[page_number - 1]
            return page.get_text("text") or ""
        finally:
            if 'doc' in locals():
                doc.close()
