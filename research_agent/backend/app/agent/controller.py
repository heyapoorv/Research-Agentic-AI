"""
Controller Agent (Research Loop Manager).
"""
import uuid
import structlog
from typing import Any
from pydantic import BaseModel, Field

from app.llm.base import LLMProvider
from app.llm.schemas import LLMMessage, MessageRole, LLMRequest
from app.agent.prompts.controller import CONTROLLER_SYSTEM_PROMPT
from app.agent.planner import PlannerTask

logger = structlog.get_logger(__name__)


# ── Schemas ───────────────────────────────────────────────────────────────────

class ResearchBudget(BaseModel):
    max_iterations: int = 3
    max_sources: int = 20
    max_searches: int = 15
    max_tool_calls: int = 50
    max_runtime: int = 600  # seconds
    max_tokens: int = 100000


class CompletenessDecision(BaseModel):
    model_config = {"populate_by_name": True}

    is_complete: bool = Field(..., description="True if evidence is sufficient, False if more research needed")
    reasoning: str = Field(default="", description="Explanation of why it is complete or what is missing")
    follow_up_tasks: list[PlannerTask] = Field(default_factory=list, description="New tasks to resolve gaps/contradictions")

    @classmethod
    def model_validate(cls, obj, *args, **kwargs):
        if isinstance(obj, dict):
            # Normalize follow_up_tasks — Gemini sometimes returns plain strings
            if "follow_up_tasks" in obj:
                normalized = []
                for i, t in enumerate(obj["follow_up_tasks"]):
                    if isinstance(t, str):
                        normalized.append({"question": t, "task_id": f"followup_{i+1}"})
                    elif isinstance(t, dict):
                        if "research_question" in t and "question" not in t:
                            t["question"] = t.pop("research_question")
                        if not t.get("task_id"):
                            t["task_id"] = f"followup_{i+1}"
                        normalized.append(t)
                obj["follow_up_tasks"] = normalized
            # Add default reasoning if missing
            if "reasoning" not in obj:
                obj["reasoning"] = "No reasoning provided"
        return super().model_validate(obj, *args, **kwargs)


# ── Core Logic ────────────────────────────────────────────────────────────────

async def execute_completeness_check(
    query: str,
    verifications: list[dict[str, Any]],
    contradictions: list[dict[str, Any]],
    iteration_count: int,
    budget: ResearchBudget,
    llm: LLMProvider
) -> tuple[CompletenessDecision, str | None]:
    """
    Evaluates if research is complete.
    Returns (decision, stop_reason). If stop_reason is not None, the loop MUST stop.
    """
    logger.info("completeness_check_start", iteration=iteration_count)
    
    # 1. Hard Stopping Conditions
    if iteration_count >= budget.max_iterations:
        logger.info("stopping_condition_met", reason="max_iterations_reached")
        return CompletenessDecision(is_complete=True, reasoning="Budget exhausted"), "max_iterations_reached"
        
    # (Other budget checks like tokens/runtime would go here if tracked in state)

    # 2. Prepare Summaries for LLM
    supported_count = sum(1 for v in verifications if v.get("status") == "SUPPORTED")
    unverified_count = sum(1 for v in verifications if v.get("status") in ["UNVERIFIED", "INSUFFICIENT_EVIDENCE"])
    
    verif_summary = f"Total Claims: {len(verifications)}. Supported: {supported_count}. Lacking Evidence: {unverified_count}."
    contra_summary = f"Unresolved Contradictions: {len(contradictions)}."

    # 3. LLM Evaluation
    messages = [
        LLMMessage(role=MessageRole.SYSTEM, content=CONTROLLER_SYSTEM_PROMPT),
        LLMMessage(role=MessageRole.USER, content=f"Query: {query}\n\nVerification Summary: {verif_summary}\nContradiction Summary: {contra_summary}")
    ]
    req = LLMRequest(messages=messages, temperature=0.1)
    
    try:
        decision, _ = await llm.generate_structured(req, CompletenessDecision)
    except Exception as exc:
        logger.error("completeness_check_failed", error=str(exc))
        # Fallback: stop if LLM fails
        return CompletenessDecision(is_complete=True, reasoning="LLM fallback stop"), "llm_failure"
        
    stop_reason = "sufficient_evidence" if decision.is_complete else None
    
    # If LLM hallucinates follow_up tasks but says complete, wipe them.
    if decision.is_complete:
        decision.follow_up_tasks = []
        
    # Inject IDs into new tasks
    for task in decision.follow_up_tasks:
        if not task.task_id:
            task.task_id = str(uuid.uuid4())
        
    return decision, stop_reason
