"""
Report, ReportSection, and Citation models.
"""
from sqlalchemy import Enum as SAEnum, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, new_uuid
from app.models.enums import ReportStatus


class Report(Base, TimestampMixin):
    """The final generated research report for a run."""

    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("run_id", "version", name="uix_run_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str | None] = mapped_column(String(1024))
    executive_summary: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ReportStatus] = mapped_column(
        SAEnum(ReportStatus, values_callable=lambda obj: [e.value for e in obj]), nullable=False, default=ReportStatus.DRAFT
    )
    # Citation Metrics
    citation_completeness: Mapped[float | None] = mapped_column(nullable=True)
    citation_correctness: Mapped[float | None] = mapped_column(nullable=True)
    
    # Human-in-the-loop reviewer notes & decision
    approval_decision: Mapped[str | None] = mapped_column(String(50), nullable=True) # Storing as string to avoid circular enum import if needed, or we can import it. Wait, I'll just use String.
    reviewer_notes: Mapped[str | None] = mapped_column(Text)

    run: Mapped["ResearchRun"] = relationship(back_populates="report")  # noqa: F821
    sections: Mapped[list["ReportSection"]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="ReportSection.section_order",
    )
    citations: Mapped[list["Citation"]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )


class ReportSection(Base, TimestampMixin):
    """An individual section within a report (e.g. 'Key Findings', 'Methodology')."""

    __tablename__ = "report_sections"
    __table_args__ = (
        Index("ix_sections_report_order", "report_id", "section_order"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_id: Mapped[str] = mapped_column(
        ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_key: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    section_order: Mapped[int] = mapped_column(Integer, nullable=False)

    report: Mapped["Report"] = relationship(back_populates="sections")


class Citation(Base, TimestampMixin):
    """
    Links a specific claim in the report to the source that supports it.
    Every citation must reference a Claim, a Source, and a Report.
    """

    __tablename__ = "citations"
    __table_args__ = (
        Index("ix_citations_report_claim", "report_id", "claim_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_id: Mapped[str] = mapped_column(
        ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[str] = mapped_column(
        ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[str] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Auto-formatted citation text (APA, MLA, etc.)
    formatted_citation: Mapped[str | None] = mapped_column(Text)

    report: Mapped["Report"] = relationship(back_populates="citations")
    claim: Mapped["Claim"] = relationship(back_populates="citations")  # noqa: F821
    source: Mapped["Source"] = relationship(back_populates="citations")  # noqa: F821
