"""
Source, Document, and DocumentChunk models.
Embeddings are stored in Qdrant – NOT here.
"""
from sqlalchemy import Enum as SAEnum, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, new_uuid
from app.models.enums import SourceReliability, SourceType


class Source(Base, TimestampMixin):
    """A single web page, PDF, or document retrieved during a run."""

    __tablename__ = "sources"
    __table_args__ = (
        Index("ix_sources_run_type", "run_id", "source_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(String(1024))
    source_type: Mapped[SourceType] = mapped_column(
        SAEnum(SourceType, values_callable=lambda obj: [e.value for e in obj]), nullable=False, default=SourceType.WEB
    )
    reliability: Mapped[SourceReliability] = mapped_column(
        SAEnum(SourceReliability, values_callable=lambda obj: [e.value for e in obj]), nullable=False, default=SourceReliability.UNKNOWN
    )
    domain: Mapped[str | None] = mapped_column(String(255), index=True)
    # Raw scraped text – used before chunking
    raw_content: Mapped[str | None] = mapped_column(Text)
    # Relevance score assigned by search agent (0-1)
    relevance_score: Mapped[float | None] = mapped_column(Float)

    run: Mapped["ResearchRun"] = relationship(back_populates="sources")  # noqa: F821
    documents: Mapped[list["Document"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    evidence_items: Mapped[list["Evidence"]] = relationship(back_populates="source")  # noqa: F821
    citations: Mapped[list["Citation"]] = relationship(back_populates="source")  # noqa: F821


class Document(Base, TimestampMixin):
    """Represents a single parsed document (HTML or PDF) from a Source."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # For PDFs stored in object storage
    storage_path: Mapped[str | None] = mapped_column(String(1024))
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    page_count: Mapped[int | None] = mapped_column(Integer)

    source: Mapped["Source"] = relationship(back_populates="documents")
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentChunk(Base, TimestampMixin):
    """
    A text chunk extracted from a Document.
    The vector embedding lives in Qdrant; this row holds the text + metadata.
    """

    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_chunks_document_idx", "document_id", "chunk_index"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # The same UUID is used as the point ID in Qdrant
    qdrant_point_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # page / section metadata stored as JSON string
    metadata_json: Mapped[str | None] = mapped_column(Text)

    document: Mapped["Document"] = relationship(back_populates="chunks")
    evidence_items: Mapped[list["Evidence"]] = relationship(back_populates="chunk")  # noqa: F821
