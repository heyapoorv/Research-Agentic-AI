"""
Claim, Evidence, Verification, and Contradiction Pydantic schemas.
"""
from app.models.enums import ClaimStatus, VerificationStatus
from app.schemas.base import AppSchema, TimestampSchema


class ClaimResponse(TimestampSchema):
    id: str
    run_id: str
    text: str
    status: ClaimStatus
    confidence_score: float | None


class EvidenceResponse(TimestampSchema):
    id: str
    source_id: str
    chunk_id: str | None
    text: str
    relevance_score: float | None


class VerificationResponse(TimestampSchema):
    id: str
    claim_id: str
    status: VerificationStatus
    confidence_score: float
    reasoning: str | None


class ContradictionResponse(TimestampSchema):
    id: str
    verification_id: str
    claim_a_id: str
    claim_b_id: str
    explanation: str | None
    severity: float | None
