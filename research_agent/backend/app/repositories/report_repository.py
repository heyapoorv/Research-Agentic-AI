"""
ReportRepository — manages Report, ReportSection, and Citation records.
"""
from typing import Sequence

from sqlalchemy import select

from app.models.enums import ReportStatus
from app.models.reports import Citation, Report, ReportSection
from app.repositories.base import BaseRepository


class ReportRepository(BaseRepository[Report]):
    model = Report

    async def get_by_run(self, run_id: str) -> Report | None:
        result = await self._session.execute(
            select(Report).where(Report.run_id == run_id)
        )
        return result.scalar_one_or_none()

    async def create_report(self, run_id: str, title: str | None = None) -> Report:
        report = Report(run_id=run_id, title=title)
        return await self.create(report)

    async def update_status(self, report_id: str, status: ReportStatus, reviewer_notes: str | None = None) -> Report | None:
        report = await self.get(report_id)
        if report:
            report.status = status
            if reviewer_notes:
                report.reviewer_notes = reviewer_notes
            await self._session.flush()
        return report

    async def add_section(
        self,
        report_id: str,
        section_key: str,
        title: str,
        content: str,
        section_order: int,
    ) -> ReportSection:
        section = ReportSection(
            report_id=report_id,
            section_key=section_key,
            title=title,
            content=content,
            section_order=section_order,
        )
        self._session.add(section)
        await self._session.flush()
        await self._session.refresh(section)
        return section

    async def add_citation(
        self,
        report_id: str,
        claim_id: str,
        source_id: str,
        formatted_citation: str | None = None,
    ) -> Citation:
        citation = Citation(
            report_id=report_id,
            claim_id=claim_id,
            source_id=source_id,
            formatted_citation=formatted_citation,
        )
        self._session.add(citation)
        await self._session.flush()
        await self._session.refresh(citation)
        return citation

    async def list_sections(self, report_id: str) -> Sequence[ReportSection]:
        result = await self._session.execute(
            select(ReportSection)
            .where(ReportSection.report_id == report_id)
            .order_by(ReportSection.section_order)
        )
        return result.scalars().all()

    async def list_citations(self, report_id: str) -> Sequence[Citation]:
        result = await self._session.execute(
            select(Citation).where(Citation.report_id == report_id)
        )
        return result.scalars().all()
