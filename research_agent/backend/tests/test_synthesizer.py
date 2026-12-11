"""
Unit tests for the Synthesis Agent.
"""
import pytest
from app.agent.synthesizer import execute_synthesis, ResearchSynthesis, SynthesisStatement
from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, LLMResponse, ModelMetadata


class MockSynthesizerLLM(LLMProvider):
    def __init__(self, hallucinate: bool = False):
        self.hallucinate = hallucinate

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
        # We simulate the LLM returning synthesis statements.
        
        kf_valid = SynthesisStatement(
            statement="Water is wet based on multiple sources.",
            source_claim_ids=["c1", "c2"]
        )
        
        # This statement cites a claim ID "c999" that does not exist in the verified input!
        kf_hallucinated = SynthesisStatement(
            statement="Fire is actually cold.",
            source_claim_ids=["c999"]
        )
        
        findings = [kf_valid, kf_hallucinated] if self.hallucinate else [kf_valid]
        
        synth = ResearchSynthesis(
            key_findings=findings,
            patterns=[],
            agreements=[],
            disagreements=[],
            limitations=[],
            conclusions=[]
        )
        return synth, LLMResponse(content="m", model="m", provider="m")


@pytest.mark.asyncio
async def test_synthesis_drops_unverified_claims():
    llm = MockSynthesizerLLM()
    # The verifications show c1 and c2 are supported, but c3 is contradicted.
    verifications = [
        {"claim_id": "c1", "status": "SUPPORTED"},
        {"claim_id": "c2", "status": "PARTIALLY_SUPPORTED"},
        {"claim_id": "c3", "status": "CONTRADICTED"}
    ]
    
    claims = [
        {"claim_id": "c1", "claim_text": "Water is wet"},
        {"claim_id": "c2", "claim_text": "Water has moisture"},
        {"claim_id": "c3", "claim_text": "Water is dry"}
    ]
    
    synth = await execute_synthesis("Is water wet?", claims, verifications, [], llm)
    
    # Valid key findings should be kept.
    assert len(synth.key_findings) == 1
    assert synth.key_findings[0].source_claim_ids == ["c1", "c2"]


@pytest.mark.asyncio
async def test_synthesis_drops_hallucinated_traces():
    # LLM will try to output a statement referencing "c999"
    llm = MockSynthesizerLLM(hallucinate=True)
    
    verifications = [
        {"claim_id": "c1", "status": "SUPPORTED"},
        {"claim_id": "c2", "status": "SUPPORTED"}
    ]
    claims = [
        {"claim_id": "c1", "claim_text": "Water is wet"},
        {"claim_id": "c2", "claim_text": "Water has moisture"}
    ]
    
    synth = await execute_synthesis("Is water wet?", claims, verifications, [], llm)
    
    # The hallucinated statement citing "c999" MUST be dropped by the validation layer.
    assert len(synth.key_findings) == 1
    assert synth.key_findings[0].statement == "Water is wet based on multiple sources."
