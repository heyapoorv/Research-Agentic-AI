"""
Unit tests for the Report + Citation Engine.
"""
import pytest
from app.agent.reporter import execute_report_generation, _validate_citations, FinalReport
from app.agent.synthesizer import ResearchSynthesis, SynthesisStatement
from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, LLMResponse, ModelMetadata


class MockReporterLLM(LLMProvider):
    def __init__(self, hallucinate_citation: bool = False):
        self.hallucinate_citation = hallucinate_citation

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
        if self.hallucinate_citation:
            markdown = "Water is wet [1]. Fire is cold [99]."
        else:
            markdown = "Water is wet [1]. The sky is blue [2]."
            
        return FinalReport(markdown=markdown), LLMResponse(content="m", model="m", provider="m")


def test_validate_citations():
    valid = {1, 2}
    # Valid markdown
    is_valid, corr, comp = _validate_citations("Blah blah [1]. Blee blee [1, 2].", valid, 2)
    assert is_valid is True
    assert corr == 1.0
    assert comp == 1.0
    
    # Missing citations
    is_valid, corr, comp = _validate_citations("No citations here.", valid, 2)
    assert is_valid is False
    assert corr == 0.0
    assert comp == 0.0

    # Invalid markdown
    is_valid, corr, comp = _validate_citations("Blah blah [3].", valid, 2)
    assert is_valid is False
    assert corr == 0.0
    assert comp == 0.0

    is_valid, corr, comp = _validate_citations("Blah blah [1, 3].", valid, 2)
    assert is_valid is False
    assert corr == 0.5
    assert comp == 0.5


@pytest.mark.asyncio
async def test_report_generation_success():
    llm = MockReporterLLM()
    
    # 1 source, 1 evidence, 1 claim, 1 statement
    sources = [{"id": "s1", "url": "http://test", "title": "Test Source"}]
    evidence = [{"evidence_id": "e1", "source_id": "s1"}]
    claims = [{"claim_id": "c1", "related_evidence_ids": ["e1"]}]
    
    synth = ResearchSynthesis(
        key_findings=[SynthesisStatement(statement="Test", source_claim_ids=["c1"])],
        patterns=[], agreements=[], disagreements=[], limitations=[], conclusions=[]
    )
    
    # Run Generation
    md, citations, is_valid, corr, comp = await execute_report_generation(synth, claims, evidence, sources, llm)
    
    # In MockReporterLLM without hallucination, it generates [1] and [2].
    # But wait, our citations array will only have index 1 (since only 1 source used).
    # This means the mock output "The sky is blue [2]." will trigger validation failure!
    # That's perfect to test.
    assert len(citations) == 1
    assert citations[0]["source_id"] == "s1"
    assert citations[0]["index"] == 1
    
    # Since mock outputs [1] and [2] but valid indices is just {1}, it should fail validation.
    assert is_valid is False
    assert corr == 0.5 # 1 out of 2 citations are valid
    assert comp == 1.0 # 1 valid citation covers the 1 expected claim
