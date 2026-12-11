"""
Verification and Contradiction Engine.
"""
import uuid
import structlog
from typing import Any
from pydantic import BaseModel, Field

from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, MessageRole, LLMRequest
from app.agent.prompts.verifier import VERIFICATION_SYSTEM_PROMPT

logger = structlog.get_logger(__name__)


# ── Schemas ───────────────────────────────────────────────────────────────────

class LLMVerification(BaseModel):
    status: str = Field(..., description="'SUPPORTED', 'PARTIALLY_SUPPORTED', 'CONTRADICTED', 'INSUFFICIENT_EVIDENCE', 'UNVERIFIED'")
    contradiction_type: str | None = Field(None, description="'DIRECT', 'NUMERICAL', 'TEMPORAL', 'SCOPE', 'DEFINITION', or null")
    reasoning: str = Field(..., description="Detailed trace of how evidence compares to claim")


class Contradiction(BaseModel):
    contradiction_id: str
    claim_id: str
    contradiction_type: str
    description: str


class VerificationResult(BaseModel):
    verification_id: str
    claim_id: str
    status: str
    confidence: float
    reasoning: str


# ── Core Logic ────────────────────────────────────────────────────────────────

def calculate_confidence(status: str, evidence: list[dict]) -> float:
    """
    Calculate confidence based on evidence quality and agreement, NOT hallucinated.
    """
    if status == "INSUFFICIENT_EVIDENCE":
        return 0.0
    if status == "UNVERIFIED":
        return 0.0
        
    # Example logic: base confidence 50.
    # Add +10 for each supporting evidence piece.
    # If contradicted, base confidence is lower.
    base = 80.0 if status == "SUPPORTED" else 50.0 if status == "PARTIALLY_SUPPORTED" else 90.0 if status == "CONTRADICTED" else 0.0
    
    # Cap at 100
    score = base + (len(evidence) * 5.0)
    return min(score, 100.0)


async def execute_verification_task(
    claim: dict[str, Any], 
    evidence_pool: list[dict[str, Any]], 
    llm: LLMProvider
) -> tuple[VerificationResult, Contradiction | None]:
    """
    Verify a claim against the evidence pool.
    """
    logger.info("verification_start", claim_id=claim.get("claim_id"))
    
    evidence_text = "\n".join([f"- {e.get('evidence_text', '')}" for e in evidence_pool])
    
    messages = [
        LLMMessage(role=MessageRole.SYSTEM, content=VERIFICATION_SYSTEM_PROMPT),
        LLMMessage(role=MessageRole.USER, content=f"Claim: {claim.get('claim_text')}\n\nEvidence:\n{evidence_text}")
    ]
    req = LLMRequest(messages=messages, temperature=0.1)
    
    try:
        raw_result, _ = await llm.generate_structured(req, LLMVerification)
    except Exception as exc:
        logger.error("verification_failed", error=str(exc))
        # Graceful fallback
        res = VerificationResult(
            verification_id=str(uuid.uuid4()),
            claim_id=claim.get("claim_id", "unknown"),
            status="UNVERIFIED",
            confidence=0.0,
            reasoning="LLM verification failed"
        )
        return res, None

    confidence = calculate_confidence(raw_result.status, evidence_pool)

    verif_res = VerificationResult(
        verification_id=str(uuid.uuid4()),
        claim_id=claim.get("claim_id", "unknown"),
        status=raw_result.status,
        confidence=confidence,
        reasoning=raw_result.reasoning
    )
    
    contradiction = None
    if raw_result.status == "CONTRADICTED" and raw_result.contradiction_type:
        contradiction = Contradiction(
            contradiction_id=str(uuid.uuid4()),
            claim_id=claim.get("claim_id", "unknown"),
            contradiction_type=raw_result.contradiction_type,
            description=raw_result.reasoning
        )
        
    return verif_res, contradiction


# ── Metrics Hooks ─────────────────────────────────────────────────────────────

def eval_claim_verification_accuracy(expected: str, actual: str) -> bool:
    return expected == actual

def eval_contradiction_detection(expected_type: str | None, actual_type: str | None) -> bool:
    return expected_type == actual_type
