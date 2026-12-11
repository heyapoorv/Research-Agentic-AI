"""
Unit tests for the Researcher Agent.
"""
import pytest
from unittest.mock import AsyncMock, patch
from app.agent.researcher import execute_research_task, SearchQueryList, SourceScore
from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, LLMResponse, ModelMetadata


class MockResearcherLLM(LLMProvider):
    def __init__(self, queries: list[str], score: int):
        self.queries = queries
        self.score = score
        self.call_count = 0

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
        self.call_count += 1
        if schema == SearchQueryList:
            return SearchQueryList(queries=self.queries), LLMResponse(content="m", model="m", provider="m")
        if schema == SourceScore:
            return SourceScore(
                authority=self.score,
                relevance=self.score,
                recency=self.score,
                primary_source=self.score,
                content_quality=self.score,
                total_score=self.score,
                reasoning="Mock reasoning"
            ), LLMResponse(content="m", model="m", provider="m")


@pytest.mark.asyncio
async def test_execute_research_task_success():
    llm = MockResearcherLLM(queries=["Q1"], score=85)
    task = {"task_id": "t1", "objective": "Find X"}
    
    result = await execute_research_task(task, llm)
    
    assert result["task_id"] == "t1"
    assert result["status"] == "completed"
    
    # 1 query gen call, plus source scoring calls for search results
    assert llm.call_count >= 2
    
    # Threshold is 50, score is 85, so valid scored sources are kept
    assert len(result["sources"]) >= 1
    assert len(result["chunks"]) >= 1


@pytest.mark.asyncio
async def test_execute_research_task_low_score():
    # Score 40 < 50 threshold
    llm = MockResearcherLLM(queries=["Q1"], score=40)
    task = {"task_id": "t1", "objective": "Find X"}
    
    result = await execute_research_task(task, llm)
    
    assert result["task_id"] == "t1"
    assert result["status"] == "completed"
    
    # Score was too low, so no sources are kept
    assert len(result["sources"]) == 0
    assert len(result["chunks"]) == 0


@pytest.mark.asyncio
async def test_execute_research_task_failure():
    # Force query generation to raise an exception
    class FailingLLM(MockResearcherLLM):
        async def generate_structured(self, request, schema):
            raise ValueError("LLM failure")
            
    llm = FailingLLM(queries=["Q1"], score=85)
    task = {"task_id": "t2", "objective": "Fail me"}
    
    result = await execute_research_task(task, llm)
    
    # Degrades gracefully, doesn't throw
    assert result["status"] == "failed"
    assert len(result["errors"]) > 0
