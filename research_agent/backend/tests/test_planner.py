"""
Unit tests for the Planner Agent.
"""
import pytest
from pydantic import BaseModel
from app.agent.planner import (
    ResearchPlan, 
    PlannerTask, 
    execute_planner,
    eval_task_completeness,
    eval_redundancy,
    eval_planning_success
)
from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, MessageRole, LLMResponse, ModelMetadata, TokenUsage, LLMRequest

class MockLLMProvider(LLMProvider):
    def __init__(self, should_fail: bool = False):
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
    async def generate_structured(self, request: LLMRequest, schema: type) -> tuple[BaseModel, LLMResponse]:
        if self.should_fail:
            raise ValueError("Mock LLM validation failure")
            
        plan = ResearchPlan(
            research_objective="Understand AI",
            subquestions=["What is it?", "How does it work?"],
            required_information=["Definitions", "Algorithms"],
            research_tasks=[
                PlannerTask(
                    task_id="t1",
                    question="What is Agentic AI?",
                    objective="Define Agentic AI",
                    search_strategy="web search",
                    source_requirements="technical blogs",
                    priority="high",
                    dependencies=[],
                    completion_criteria="Clear definition found."
                ),
                PlannerTask(
                    task_id="t2",
                    question="How do LLMs work?",
                    objective="Explain LLMs",
                    search_strategy="academic search",
                    source_requirements="papers",
                    priority="high",
                    dependencies=["t1"],
                    completion_criteria="Technical explanation found."
                )
            ],
            source_requirements="Reliable sources only",
            source_diversity_requirements="Mix of academia and industry",
            comparisons=["Agentic AI vs Traditional AI"],
            expected_claims=["Agentic AI is autonomous"],
            completion_criteria="All tasks completed."
        )
        return plan, LLMResponse(content="mock", model="mock", provider="mock")


@pytest.mark.asyncio
async def test_execute_planner_success():
    llm = MockLLMProvider(should_fail=False)
    plan = await execute_planner("Tell me about Agentic AI", llm)
    
    assert plan is not None
    assert len(plan.research_tasks) == 2
    assert plan.research_tasks[0].task_id == "t1"
    assert plan.research_tasks[1].dependencies == ["t1"]


@pytest.mark.asyncio
async def test_execute_planner_failure():
    llm = MockLLMProvider(should_fail=True)
    plan = await execute_planner("Tell me about Agentic AI", llm)
    
    # Should safely fail and return None
    assert plan is None


def test_planner_eval_metrics():
    plan = ResearchPlan(
        research_objective="test",
        subquestions=[],
        required_information=[],
        research_tasks=[
            PlannerTask(
                task_id="1", question="q", objective="This is a long objective",
                search_strategy="", source_requirements="", priority="",
                dependencies=[], completion_criteria="This is a long criteria"
            ),
            PlannerTask(
                task_id="2", question="q", objective="This is a long objective",  # Duplicate objective
                search_strategy="", source_requirements="", priority="",
                dependencies=[], completion_criteria="Short"
            )
        ],
        source_requirements="",
        source_diversity_requirements="",
        completion_criteria=""
    )
    
    completeness = eval_task_completeness(plan)
    assert completeness == 0.5  # Task 1 is complete, Task 2 has short criteria
    
    redundancy = eval_redundancy(plan)
    assert redundancy == 0.5  # 2 tasks, 1 unique objective -> (2-1)/2
    
    # Not successful because redundancy is 0.5 (must be < 0.2)
    assert not eval_planning_success(plan)
