"""
Unit tests for the Research Controller (Loop Agent).
"""
import pytest
from app.agent.controller import execute_completeness_check, ResearchBudget, CompletenessDecision
from app.agent.planner import PlannerTask
from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, LLMResponse, ModelMetadata


class MockControllerLLM(LLMProvider):
    def __init__(self, is_complete: bool, follow_up: bool = False):
        self.is_complete = is_complete
        self.follow_up = follow_up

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
        tasks = []
        if not self.is_complete and self.follow_up:
            tasks.append(
                PlannerTask(
                    task_id="new_1",
                    question="What about X?",
                    objective="Find X",
                    search_strategy="Web",
                    source_requirements="Any",
                    priority="high",
                    dependencies=[],
                    completion_criteria="Found X"
                )
            )
            
        result = CompletenessDecision(
            is_complete=self.is_complete,
            reasoning="Mock reasoning",
            follow_up_tasks=tasks
        )
        return result, LLMResponse(content="m", model="m", provider="m")


@pytest.mark.asyncio
async def test_completeness_check_max_iterations():
    llm = MockControllerLLM(is_complete=False, follow_up=True)
    budget = ResearchBudget(max_iterations=3)
    
    # 3 >= max_iterations (3), should force stop
    decision, stop_reason = await execute_completeness_check(
        query="Test query",
        verifications=[],
        contradictions=[],
        iteration_count=3,
        budget=budget,
        llm=llm
    )
    
    assert decision.is_complete is True
    assert stop_reason == "max_iterations_reached"
    assert len(decision.follow_up_tasks) == 0


@pytest.mark.asyncio
async def test_completeness_check_loop_continue():
    llm = MockControllerLLM(is_complete=False, follow_up=True)
    budget = ResearchBudget(max_iterations=3)
    
    # iteration 1, not complete -> should generate follow_up tasks and loop
    decision, stop_reason = await execute_completeness_check(
        query="Test query",
        verifications=[],
        contradictions=[],
        iteration_count=1,
        budget=budget,
        llm=llm
    )
    
    assert decision.is_complete is False
    assert stop_reason is None
    assert len(decision.follow_up_tasks) == 1
    assert decision.follow_up_tasks[0].task_id == "new_1"


@pytest.mark.asyncio
async def test_completeness_check_sufficient_evidence():
    llm = MockControllerLLM(is_complete=True, follow_up=False)
    budget = ResearchBudget(max_iterations=3)
    
    decision, stop_reason = await execute_completeness_check(
        query="Test query",
        verifications=[{"status": "SUPPORTED"}],
        contradictions=[],
        iteration_count=1,
        budget=budget,
        llm=llm
    )
    
    assert decision.is_complete is True
    assert stop_reason == "sufficient_evidence"
    assert len(decision.follow_up_tasks) == 0
