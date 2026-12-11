"""
SourceRepository, ClaimRepository, EvidenceRepository.
"""
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.claims import Claim, ClaimEvidence, Evidence
from app.models.enums import ClaimStatus, SourceType
from app.models.sources import DocumentChunk, Source
from app.repositories.base import BaseRepository


class SourceRepository(BaseRepository[Source]):
    model = Source

    async def list_for_run(self, run_id: str) -> Sequence[Source]:
        result = await self._session.execute(
            select(Source).where(Source.run_id == run_id)
        )
        return result.scalars().all()

    async def create_source(
        self,
        run_id: str,
        url: str,
        source_type: SourceType,
        title: str | None = None,
        domain: str | None = None,
        relevance_score: float | None = None,
    ) -> Source:
        source = Source(
            run_id=run_id,
            url=url,
            source_type=source_type,
            title=title,
            domain=domain,
            relevance_score=relevance_score,
        )
        return await self.create(source)


class ClaimRepository(BaseRepository[Claim]):
    model = Claim

    async def list_for_run(self, run_id: str) -> Sequence[Claim]:
        result = await self._session.execute(
            select(Claim).where(Claim.run_id == run_id)
        )
        return result.scalars().all()

    async def list_verified(self, run_id: str) -> Sequence[Claim]:
        result = await self._session.execute(
            select(Claim).where(
                Claim.run_id == run_id,
                Claim.status == ClaimStatus.VERIFIED,
            )
        )
        return result.scalars().all()

    async def create_claim(self, run_id: str, text: str) -> Claim:
        claim = Claim(run_id=run_id, text=text)
        return await self.create(claim)

    async def update_status(
        self, claim_id: str, status: ClaimStatus, confidence: float | None = None
    ) -> Claim | None:
        claim = await self.get(claim_id)
        if claim:
            claim.status = status
            if confidence is not None:
                claim.confidence_score = confidence
            await self._session.flush()
        return claim


class EvidenceRepository(BaseRepository[Evidence]):
    model = Evidence

    async def create_evidence(
        self,
        source_id: str,
        text: str,
        chunk_id: str | None = None,
        relevance_score: float | None = None,
    ) -> Evidence:
        evidence = Evidence(
            source_id=source_id,
            text=text,
            chunk_id=chunk_id,
            relevance_score=relevance_score,
        )
        return await self.create(evidence)

    async def link_to_claim(
        self, claim_id: str, evidence_id: str, supports: bool = True
    ) -> ClaimEvidence:
        link = ClaimEvidence(claim_id=claim_id, evidence_id=evidence_id, supports=supports)
        self._session.add(link)
        await self._session.flush()
        return link
