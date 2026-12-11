"""
Claim, Evidence, ClaimEvidence (join), Verification, and Contradiction models.
Every claim must be traceable through evidence to a source.
"""
from sqlalchemy import (
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, new_uuid
from app.models.enums import ClaimStatus, VerificationStatus


class Claim(Base, TimestampMixin):
    """
    A single factual assertion extracted by the Extraction Agent.
    Status progresses: extracted → verified | contradicted | unverifiable.
    """

    __tablename__ = "claims"
    __table_args__ = (
        Index("ix_claims_run_status", "run_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ClaimStatus] = mapped_column(
        SAEnum(ClaimStatus, values_callable=lambda obj: [e.value for e in obj]), nullable=False, default=ClaimStatus.EXTRACTED
    )
    # 0–1 confidence assigned by Verification Agent
    confidence_score: Mapped[float | None] = mapped_column(Float)

    run: Mapped["ResearchRun"] = relationship(back_populates="claims")  # noqa: F821
    claim_evidence: Mapped[list["ClaimEvidence"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    verifications: Mapped[list["Verification"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    citations: Mapped[list["Citation"]] = relationship(back_populates="claim")  # noqa: F821


class Evidence(Base, TimestampMixin):
    """
    A piece of text that supports or refutes one or more claims.
    Must reference the source AND optionally the exact chunk.
    """

    __tablename__ = "evidence"
    __table_args__ = (
        Index("ix_evidence_source", "source_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Optional: pinpoint the exact chunk this evidence came from
    chunk_id: Mapped[str | None] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="SET NULL"), index=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    relevance_score: Mapped[float | None] = mapped_column(Float)

    source: Mapped["Source"] = relationship(back_populates="evidence_items")  # noqa: F821
    chunk: Mapped["DocumentChunk | None"] = relationship(back_populates="evidence_items")  # noqa: F821
    claim_evidence: Mapped[list["ClaimEvidence"]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan"
    )


class ClaimEvidence(Base, TimestampMixin):
    """Many-to-many join between Claim and Evidence (with support/refute polarity)."""

    __tablename__ = "claim_evidence"
    __table_args__ = (
        UniqueConstraint("claim_id", "evidence_id", name="uq_claim_evidence"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    claim_id: Mapped[str] = mapped_column(
        ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # True = supports the claim, False = refutes it
    supports: Mapped[bool] = mapped_column(nullable=False, default=True)
    relevance_score: Mapped[float | None] = mapped_column(Float)

    claim: Mapped["Claim"] = relationship(back_populates="claim_evidence")
    evidence: Mapped["Evidence"] = relationship(back_populates="claim_evidence")


class Verification(Base, TimestampMixin):
    """
    Result of the Verification Agent cross-checking a claim
    against all collected evidence.
    """

    __tablename__ = "verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    claim_id: Mapped[str] = mapped_column(
        ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[VerificationStatus] = mapped_column(
        SAEnum(VerificationStatus, values_callable=lambda obj: [e.value for e in obj]), nullable=False
    )
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    reasoning: Mapped[str | None] = mapped_column(Text)
    # Sources consulted during verification (JSON list of source IDs)
    sources_checked_json: Mapped[str | None] = mapped_column(Text)

    claim: Mapped["Claim"] = relationship(back_populates="verifications")
    contradictions: Mapped[list["Contradiction"]] = relationship(
        back_populates="verification", cascade="all, delete-orphan"
    )


class Contradiction(Base, TimestampMixin):
    """
    Records a conflict between two claims detected during verification.
    Both claim_a and claim_b reference rows in the claims table.
    """

    __tablename__ = "contradictions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    verification_id: Mapped[str] = mapped_column(
        ForeignKey("verifications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_a_id: Mapped[str] = mapped_column(
        ForeignKey("claims.id", ondelete="CASCADE"), nullable=False
    )
    claim_b_id: Mapped[str] = mapped_column(
        ForeignKey("claims.id", ondelete="CASCADE"), nullable=False
    )
    explanation: Mapped[str | None] = mapped_column(Text)
    severity: Mapped[float | None] = mapped_column(Float)  # 0–1

    verification: Mapped["Verification"] = relationship(back_populates="contradictions")
