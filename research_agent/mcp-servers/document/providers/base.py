"""
Base Document Processor.
"""
import abc
import hashlib
from schemas import DocumentChunk


class DocumentProcessor(abc.ABC):
    """Base interface for all document processors."""

    def compute_hash(self, content: bytes) -> str:
        """Compute SHA-256 hash of document content."""
        return hashlib.sha256(content).hexdigest()

    def chunk_text(
        self,
        text: str,
        document_id: str,
        source_id: str,
        page_number: int | None = None,
        chunk_size: int = 1000,
        chunk_overlap: int = 100,
        metadata: dict | None = None,
    ) -> list[DocumentChunk]:
        """Split text into overlapping chunks, maintaining precise character offsets."""
        if not text:
            return []

        chunks = []
        start = 0
        idx = 0
        text_len = len(text)
        
        while start < text_len:
            end = min(start + chunk_size, text_len)
            chunk_text = text[start:end]
            chunks.append(
                DocumentChunk(
                    document_id=document_id,
                    source_id=source_id,
                    chunk_index=idx,
                    page_number=page_number,
                    text=chunk_text,
                    start_char_offset=start,
                    end_char_offset=end,
                    metadata=metadata or {},
                )
            )
            if end == text_len:
                break
            start += chunk_size - chunk_overlap
            idx += 1
            
        return chunks
