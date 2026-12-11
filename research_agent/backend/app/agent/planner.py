"""
Planner module. Contains schemas, logic, and evaluation metrics.
"""
from typing import Optional
import structlog
from pydantic import BaseModel, Field

from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, MessageRole, LLMRequest
from app.agent.prompts.planner import PLANNER_SYSTEM_PROMPT

logger = structlog.get_logger(__name__)


# ── Schemas ───────────────────────────────────────────────────────────────────

class PlannerTask(BaseModel):
    model_config = {"populate_by_name": True}
    
    task_id: str = Field(default="task_1", description="Unique string identifier (e.g., 'task_1')")
    question: str = Field(..., description="The specific question this task answers", alias="research_question", validation_alias="research_question")
    objective: str = Field(default="", description="What the task aims to achieve")
    search_strategy: str = Field(default="web search", description="The approach (e.g., 'web search', 'academic paper retrieval')")
    source_requirements: str = Field(default="general sources", description="Types of sources needed")
    priority: str = Field(default="high", description="'high', 'medium', or 'low'")
    dependencies: list[str] = Field(default_factory=list, description="List of task_ids that must finish before this task starts")
    completion_criteria: str = Field(default="sufficient evidence gathered", description="How we know the task is done")

    @classmethod
    def model_validate(cls, obj, *args, **kwargs):
        if isinstance(obj, str):
            # Gemini sometimes returns plain strings instead of objects for follow_up_tasks
            return cls(question=obj, task_id=f"task_{hash(obj) % 1000}")
        if isinstance(obj, dict):
            # Handle alternate field names Gemini sometimes uses
            if "research_question" in obj and "question" not in obj:
                obj["question"] = obj.pop("research_question")
            if "task_description" in obj and "question" not in obj:
                obj["question"] = obj.pop("task_description")
            if "description" in obj and "question" not in obj:
                obj["question"] = obj.pop("description")
            if not obj.get("task_id"):
                obj["task_id"] = f"task_{len(obj)}"
        return super().model_validate(obj, *args, **kwargs)


class ResearchPlan(BaseModel):
    model_config = {"populate_by_name": True}

    research_objective: str = Field(default="", alias="research_question", validation_alias="research_question")
    subquestions: list[str] = Field(default_factory=list)
    required_information: list[str] = Field(default_factory=list)
    research_tasks: list[PlannerTask] = Field(default_factory=list)
    source_requirements: str = Field(default="general")
    source_diversity_requirements: str = Field(default="varied")
    comparisons: list[str] = Field(default_factory=list)
    expected_claims: list[str] = Field(default_factory=list)
    completion_criteria: str = Field(default="sufficient evidence gathered")

    @classmethod
    def model_validate(cls, obj, *args, **kwargs):
        if isinstance(obj, dict):
            # Handle the case where Gemini returns 'research_question' instead of 'research_objective'
            if "research_question" in obj and "research_objective" not in obj:
                obj["research_objective"] = obj.pop("research_question")
            # Handle alternate task field names
            for alt_key in ["tasks", "research_subtasks", "sub_tasks"]:
                if alt_key in obj and "research_tasks" not in obj:
                    obj["research_tasks"] = obj.pop(alt_key)
            # Normalize each task  
            if "research_tasks" in obj:
                normalized = []
                for t in obj["research_tasks"]:
                    if isinstance(t, str):
                        normalized.append({"question": t, "task_id": f"task_{len(normalized)+1}"})
                    elif isinstance(t, dict):
                        if "research_question" in t and "question" not in t:
                            t["question"] = t.pop("research_question")
                        if not t.get("task_id"):
                            t["task_id"] = f"task_{len(normalized)+1}"
                        normalized.append(t)
                obj["research_tasks"] = normalized
        return super().model_validate(obj, *args, **kwargs)


# ── Execution Logic ───────────────────────────────────────────────────────────

async def execute_planner(user_query: str, llm_provider: LLMProvider) -> ResearchPlan | None:
    """
    Executes the planner agent with built-in retry logic.
    Fails safely by returning None if validation continuously fails.
    """
    logger.info("planner_agent_start", query=user_query)

    messages = [
        LLMMessage(role=MessageRole.SYSTEM, content=PLANNER_SYSTEM_PROMPT),
        LLMMessage(role=MessageRole.USER, content=f"Research Question: {user_query}")
    ]

    try:
        req = LLMRequest(messages=messages, temperature=0.2)
        plan, _ = await llm_provider.generate_structured(
            request=req,
            schema=ResearchPlan
        )
        logger.info("planner_agent_success", tasks=len(plan.research_tasks))
        return plan
    except Exception as exc:
        logger.error("planner_agent_failed", error=str(exc))
        return None


# ── Evaluation Metrics ────────────────────────────────────────────────────────

def eval_task_completeness(plan: ResearchPlan) -> float:
    """Mock metric: Ratio of tasks that have all fields deeply populated."""
    if not plan.research_tasks:
        return 0.0
    complete = sum(1 for t in plan.research_tasks if len(t.completion_criteria) > 10 and len(t.objective) > 10)
    return complete / len(plan.research_tasks)


def eval_task_relevance(plan: ResearchPlan, query: str) -> float:
    """Mock metric: Semantic overlap between tasks and query."""
    return 0.9  # Stub for real embedding cosine similarity


def eval_redundancy(plan: ResearchPlan) -> float:
    """Mock metric: Penalty for tasks with identical objectives."""
    if len(plan.research_tasks) < 2:
        return 0.0
    objectives = [t.objective.lower() for t in plan.research_tasks]
    duplicates = len(objectives) - len(set(objectives))
    return duplicates / len(objectives)


def eval_planning_success(plan: ResearchPlan) -> bool:
    """Aggregate metric."""
    return len(plan.research_tasks) > 0 and eval_redundancy(plan) < 0.2
