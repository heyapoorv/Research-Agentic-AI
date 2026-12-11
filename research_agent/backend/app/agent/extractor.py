"""
Extractor Agent. Handles converting raw chunks into claims and evidence.
"""
import uuid
import structlog
from typing import Any
from pydantic import BaseModel, Field

from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, MessageRole, LLMRequest
from app.agent.prompts.extractor import EXTRACTION_SYSTEM_PROMPT

logger = structlog.get_logger(__name__)


# ── Schemas ───────────────────────────────────────────────────────────────────

class ExtractedEvidence(BaseModel):
    evidence_id: str = Field(..., description="Local ID like e1")
    evidence_text: str = Field(..., description="Verbatim text from chunk")
    context: str = Field(..., description="Context or explanation")


class ExtractedClaim(BaseModel):
    claim_id: str = Field(..., description="Local ID like c1")
    claim_text: str = Field(..., description="Synthesized claim")
    claim_type: str = Field(..., description="'factual', 'statistical', 'opinion'")
    importance: str = Field(..., description="'high', 'medium', 'low'")
    related_evidence_ids: list[str] = Field(..., description="List of evidence_ids supporting this claim")


class ExtractionResult(BaseModel):
    evidence: list[ExtractedEvidence]
    claims: list[ExtractedClaim]


# Final output schemas stored in state
class Evidence(BaseModel):
    evidence_id: str
    source_id: str
    chunk_id: str
    page_number: int | None = None
    evidence_text: str
    context: str
    extraction_method: str = "llm"


class Claim(BaseModel):
    claim_id: str
    claim_text: str
    claim_type: str
    importance: str
    research_id: str
    related_evidence_ids: list[str] = Field(default_factory=list)


class ClaimEvidenceRelationship(BaseModel):
    claim_id: str
    evidence_id: str
    relationship_type: str = "SUPPORTS"


# ── Core Logic ────────────────────────────────────────────────────────────────

async def execute_extraction_task(
    chunk: dict[str, Any], 
    research_id: str, 
    llm: LLMProvider
) -> tuple[list[Evidence], list[Claim], list[ClaimEvidenceRelationship]]:
    """
    Process a single chunk to extract evidence and claims, validating strict invariants.
    """
    logger.info("extraction_start", chunk_id=chunk.get("chunk_id"))
    
    messages = [
        LLMMessage(role=MessageRole.SYSTEM, content=EXTRACTION_SYSTEM_PROMPT),
        LLMMessage(role=MessageRole.USER, content=f"Chunk Text: {chunk.get('text', '')}")
    ]
    req = LLMRequest(messages=messages, temperature=0.1)
    
    try:
        raw_result, _ = await llm.generate_structured(req, ExtractionResult)
    except Exception as exc:
        logger.error("extraction_failed", error=str(exc))
        return [], [], []

    # Validation: Filter claims without valid evidence references
    valid_evidence_ids = {e.evidence_id for e in raw_result.evidence}
    valid_claims = []
    
    for c in raw_result.claims:
        # Check invariant: No claim without evidence
        valid_refs = [eid for eid in c.related_evidence_ids if eid in valid_evidence_ids]
        if valid_refs:
            c.related_evidence_ids = valid_refs
            valid_claims.append(c)
        else:
            logger.warning("dropped_unsupported_claim", claim_text=c.claim_text)

    # Map to final output schemas preserving provenance
    final_evidence = []
    evidence_id_map = {}  # Maps local LLM id (e1) to global UUID
    
    for e in raw_result.evidence:
        global_eid = str(uuid.uuid4())
        evidence_id_map[e.evidence_id] = global_eid
        final_evidence.append(Evidence(
            evidence_id=global_eid,
            source_id=chunk.get("source_id", "unknown"),
            chunk_id=chunk.get("chunk_id", "unknown"),
            page_number=chunk.get("page_number"),
            evidence_text=e.evidence_text,
            context=e.context
        ))
        
    final_claims = []
    relationships = []
    
    for c in valid_claims:
        global_cid = str(uuid.uuid4())
        mapped_evidence_ids = [evidence_id_map[local_eid] for local_eid in c.related_evidence_ids]
        final_claims.append(Claim(
            claim_id=global_cid,
            claim_text=c.claim_text,
            claim_type=c.claim_type,
            importance=c.importance,
            research_id=research_id,
            related_evidence_ids=mapped_evidence_ids,
        ))
        
        # Build relationships
        for global_eid in mapped_evidence_ids:
            relationships.append(ClaimEvidenceRelationship(
                claim_id=global_cid,
                evidence_id=global_eid,
                relationship_type="SUPPORTS"
            ))
            
    return final_evidence, final_claims, relationships
