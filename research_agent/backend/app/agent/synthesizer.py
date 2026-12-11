"""
Synthesis Agent.
"""
import structlog
from typing import Any
from pydantic import BaseModel, Field

from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, MessageRole, LLMRequest
from app.agent.prompts.synthesizer import SYNTHESIS_SYSTEM_PROMPT

logger = structlog.get_logger(__name__)


# ── Schemas ───────────────────────────────────────────────────────────────────

class SynthesisStatement(BaseModel):
    statement: str = Field(..., description="The synthesized factual point or conclusion")
    source_claim_ids: list[str] = Field(..., description="List of claim_ids from the verified inputs that support this statement")


class ResearchSynthesis(BaseModel):
    key_findings: list[SynthesisStatement]
    patterns: list[SynthesisStatement]
    agreements: list[SynthesisStatement]
    disagreements: list[SynthesisStatement]
    limitations: list[SynthesisStatement]
    conclusions: list[SynthesisStatement]


# ── Core Logic ────────────────────────────────────────────────────────────────

def _validate_synthesis_statements(statements: list[SynthesisStatement], valid_claim_ids: set[str]) -> list[SynthesisStatement]:
    """Drops statements that hallucinate source claims."""
    validated = []
    for stmt in statements:
        # Check if ALL cited claim IDs actually exist in the inputs
        if stmt.source_claim_ids and all(cid in valid_claim_ids for cid in stmt.source_claim_ids):
            validated.append(stmt)
        else:
            logger.warning("dropped_hallucinated_synthesis", statement=stmt.statement, cited=stmt.source_claim_ids)
    return validated


async def execute_synthesis(
    query: str,
    claims: list[dict[str, Any]],
    verifications: list[dict[str, Any]],
    contradictions: list[dict[str, Any]],
    llm: LLMProvider
) -> ResearchSynthesis:
    """
    Synthesize verified claims into high-level patterns and conclusions.
    """
    logger.info("synthesis_start", query=query)
    
    # 1. Filter out unsupported claims
    supported_claim_ids = {
        v.get("claim_id") for v in verifications 
        if v.get("status") in ["SUPPORTED", "PARTIALLY_SUPPORTED"]
    }
    
    verified_claims = [c for c in claims if c.get("claim_id") in supported_claim_ids]
    
    if not verified_claims:
        logger.warning("synthesis_no_verified_claims")
        return ResearchSynthesis(
            key_findings=[], patterns=[], agreements=[], disagreements=[], limitations=[], conclusions=[]
        )
        
    # 2. Prepare payload for LLM
    claims_text = "\n".join([f"[{c.get('claim_id')}]: {c.get('claim_text')}" for c in verified_claims])
    contradictions_text = "\n".join([f"Contradiction between {c.get('claim_id')} ({c.get('contradiction_type')}): {c.get('description')}" for c in contradictions])
    
    prompt = f"Original Query: {query}\n\nVerified Claims:\n{claims_text}\n\nContradictions:\n{contradictions_text}"

    messages = [
        LLMMessage(role=MessageRole.SYSTEM, content=SYNTHESIS_SYSTEM_PROMPT),
        LLMMessage(role=MessageRole.USER, content=prompt)
    ]
    req = LLMRequest(messages=messages, temperature=0.3)
    
    try:
        raw_synth, _ = await llm.generate_structured(req, ResearchSynthesis)
    except Exception as exc:
        logger.error("synthesis_failed", error=str(exc))
        return ResearchSynthesis(
            key_findings=[], patterns=[], agreements=[], disagreements=[], limitations=[], conclusions=[]
        )
        
    # 3. Post-generation validation
    valid_ids = supported_claim_ids.copy()
    
    validated_synth = ResearchSynthesis(
        key_findings=_validate_synthesis_statements(raw_synth.key_findings, valid_ids),
        patterns=_validate_synthesis_statements(raw_synth.patterns, valid_ids),
        agreements=_validate_synthesis_statements(raw_synth.agreements, valid_ids),
        disagreements=_validate_synthesis_statements(raw_synth.disagreements, valid_ids),
        limitations=_validate_synthesis_statements(raw_synth.limitations, valid_ids),
        conclusions=_validate_synthesis_statements(raw_synth.conclusions, valid_ids),
    )
    
    return validated_synth
