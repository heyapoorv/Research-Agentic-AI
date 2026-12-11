"""
Unit tests for the Verification and Contradiction Engine.
"""
import pytest
from app.agent.verifier import execute_verification_task, LLMVerification, calculate_confidence
from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, LLMResponse, ModelMetadata


class MockVerifierLLM(LLMProvider):
    def __init__(self, status: str, contradiction_type: str | None = None, should_fail: bool = False):
        self.status = status
        self.contradiction_type = contradiction_type
        self.should_fail = should_fail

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
            raise ValueError("LLM Verification Error")
            
        result = LLMVerification(
            status=self.status,
            contradiction_type=self.contradiction_type,
            reasoning="Mock reasoning trace"
        )
        return result, LLMResponse(content="m", model="m", provider="m")


@pytest.mark.asyncio
async def test_verification_supported():
    llm = MockVerifierLLM(status="SUPPORTED")
    claim = {"claim_id": "c1", "claim_text": "Water is wet"}
    evidence = [{"evidence_id": "e1", "evidence_text": "Water is indeed wet"}]
    
    verif, contra = await execute_verification_task(claim, evidence, llm)
    
    assert verif.claim_id == "c1"
    assert verif.status == "SUPPORTED"
    assert verif.confidence == 85.0  # 80 base + (1 * 5)
    assert contra is None


@pytest.mark.asyncio
async def test_verification_contradicted_numerical():
    llm = MockVerifierLLM(status="CONTRADICTED", contradiction_type="NUMERICAL")
    claim = {"claim_id": "c2", "claim_text": "Revenue is 10M"}
    evidence = [{"evidence_id": "e2", "evidence_text": "Revenue was 12M"}]
    
    verif, contra = await execute_verification_task(claim, evidence, llm)
    
    assert verif.status == "CONTRADICTED"
    assert verif.confidence == 95.0  # 90 base + 5
    assert contra is not None
    assert contra.contradiction_type == "NUMERICAL"
    assert contra.claim_id == "c2"


@pytest.mark.asyncio
async def test_verification_failure_fallback():
    llm = MockVerifierLLM(status="SUPPORTED", should_fail=True)
    claim = {"claim_id": "c3"}
    
    verif, contra = await execute_verification_task(claim, [], llm)
    
    assert verif.status == "UNVERIFIED"
    assert verif.confidence == 0.0
    assert contra is None


def test_calculate_confidence():
    assert calculate_confidence("INSUFFICIENT_EVIDENCE", []) == 0.0
    assert calculate_confidence("SUPPORTED", [1, 2, 3, 4, 5]) == 100.0  # Cap at 100
    assert calculate_confidence("PARTIALLY_SUPPORTED", [1]) == 55.0
