"""
Unit tests for the Evidence + Claim Extractor Agent.
"""
import pytest
from app.agent.extractor import execute_extraction_task, ExtractedEvidence, ExtractedClaim, ExtractionResult
from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, LLMResponse, ModelMetadata


class MockExtractorLLM(LLMProvider):
    def __init__(self, should_fail: bool = False, missing_evidence: bool = False):
        self.should_fail = should_fail
        self.missing_evidence = missing_evidence

    def count_tokens(self, text: str) -> int:
        return 1

    async def generate(self, messages: list[LLMMessage], **kwargs) -> LLMResponse:
        return LLMResponse(content="mock", model="mock", provider="mock")

    async def stream(self, messages: list[LLMMessage], **kwargs):
        yield "mock"

    @property
    def model_metadata(self) -> ModelMetadata:
        return ModelMetadata(name="mock", provider="mock", max_context_tokens=1000)

    async def generate_structured(self, request, schema: type):
        if self.should_fail:
            raise ValueError("LLM Error")
            
        # Create one valid evidence
        ev1 = ExtractedEvidence(evidence_id="e1", evidence_text="Water is wet.", context="Fact")
        
        # Create claims
        cl1 = ExtractedClaim(
            claim_id="c1", 
            claim_text="Water has moisture.", 
            claim_type="factual", 
            importance="high", 
            related_evidence_ids=["e1"]
        )
        
        cl_invalid = ExtractedClaim(
            claim_id="c2",
            claim_text="Fire is hot.",
            claim_type="factual",
            importance="high",
            related_evidence_ids=["e999"] # Missing evidence reference!
        )
        
        claims = [cl1, cl_invalid] if self.missing_evidence else [cl1]
        
        result = ExtractionResult(evidence=[ev1], claims=claims)
        return result, LLMResponse(content="m", model="m", provider="m")


@pytest.mark.asyncio
async def test_extraction_success():
    llm = MockExtractorLLM()
    chunk = {"chunk_id": "chunk_123", "source_id": "src_1", "page_number": 5, "text": "Water is wet."}
    
    evidence, claims, rels = await execute_extraction_task(chunk, "req-1", llm)
    
    assert len(evidence) == 1
    assert evidence[0].page_number == 5
    assert evidence[0].chunk_id == "chunk_123"
    
    assert len(claims) == 1
    assert len(rels) == 1
    assert rels[0].claim_id == claims[0].claim_id
    assert rels[0].evidence_id == evidence[0].evidence_id


@pytest.mark.asyncio
async def test_extraction_drops_unsupported_claims():
    # LLM returns a claim that references "e999" which doesn't exist
    llm = MockExtractorLLM(missing_evidence=True)
    chunk = {"chunk_id": "chunk_123", "source_id": "src_1", "text": "Water is wet. Fire is hot."}
    
    evidence, claims, rels = await execute_extraction_task(chunk, "req-1", llm)
    
    # Still only 1 claim should be kept, the invalid one is dropped!
    assert len(evidence) == 1
    assert len(claims) == 1
    assert claims[0].claim_text == "Water has moisture."
    assert len(rels) == 1


@pytest.mark.asyncio
async def test_extraction_failure_degrades_gracefully():
    llm = MockExtractorLLM(should_fail=True)
    chunk = {"chunk_id": "chunk_123"}
    
    evidence, claims, rels = await execute_extraction_task(chunk, "req-1", llm)
    
    assert evidence == []
    assert claims == []
    assert rels == []
