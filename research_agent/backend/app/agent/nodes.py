"""
Placeholder nodes for the Research Agent LangGraph.
"""
import structlog
from langgraph.types import Send
from .state import ResearchState, ResearchTask
from .planner import execute_planner
from .researcher import execute_research_task
from .extractor import execute_extraction_task
from .verifier import execute_verification_task
from .controller import execute_completeness_check, ResearchBudget
from .synthesizer import execute_synthesis, ResearchSynthesis
from .reporter import execute_report_generation
from app.llm import get_llm_provider

logger = structlog.get_logger(__name__)


def initialize_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="initialize", research_id=state["research_id"])
    return {"current_agent": "system", "progress": 0.05}


async def planner_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="planner", research_id=state.get("research_id"), query=state.get("user_query"))
    llm = get_llm_provider()
    
    plan = await execute_planner(state["user_query"], llm)
    
    if not plan:
        logger.error("planner_failed")
        return {"current_agent": "planner", "errors": ["Planner failed to generate valid output"], "progress": 0.1}

    # Map PlannerTasks to ResearchTasks for the state (ensure unique task_ids across revisions)
    import uuid
    existing_ids = {t.get("task_id") for t in state.get("tasks", [])}
    mapped_tasks = []
    for t in plan.research_tasks:
        tid = t.task_id
        if tid in existing_ids:
            tid = f"{tid}_{uuid.uuid4().hex[:6]}"
        existing_ids.add(tid)
        mapped_tasks.append(ResearchTask(
            task_id=tid,
            description=t.question,
            status="pending",
            assigned_to=None
        ))
        
    logger.info("node_execution_completed", node="planner", tasks_generated=len(mapped_tasks))
    return {
        "current_agent": "planner",
        "research_plan": plan.research_objective,
        "tasks": mapped_tasks,
        "progress": 0.1
    }


def task_dispatcher_node(state: ResearchState):
    logger.info("node_execution", node="task_dispatcher")
    
    # Identify pending tasks
    pending_tasks = [t for t in state.get("tasks", []) if (t.get("status") == "pending" if isinstance(t, dict) else t.status == "pending")]
    if not pending_tasks:
        return {"current_agent": "dispatcher", "progress": 0.15}
    
    # We don't return state here, we return a list of Send objects for LangGraph routing.
    # This must be done via a conditional edge in graph.py, but we can set up the node.
    return {"current_agent": "dispatcher", "progress": 0.15}

async def research_node(task: ResearchTask) -> dict:
    """Note: This node receives a single ResearchTask due to Send mapping."""
    logger.info("node_execution", node="research", task_id=task.get("task_id"), description=task.get("description"))
    llm = get_llm_provider()
    
    result = await execute_research_task(task, llm)
    
    status_update = "completed_tasks" if result["status"] == "completed" else "failed_tasks"
    
    logger.info("node_execution_completed", node="research", task_id=task.get("task_id"), status=result["status"], sources_count=len(result.get("sources", [])))
    return {
        status_update: [result["task_id"]],
        "sources": result.get("sources", []),
        "chunks": result.get("chunks", []),
        "errors": result.get("errors", [])
    }


async def extraction_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="extraction", chunks_count=len(state.get("chunks", [])))
    llm = get_llm_provider()
    
    all_evidence = []
    all_claims = []
    
    # In a real system, we'd map this via LangGraph Send or asyncio.gather
    for chunk in state.get("chunks", []):
        ev, cl, rels = await execute_extraction_task(chunk, state.get("research_id", "unknown"), llm)
        all_evidence.extend([e.model_dump() for e in ev])
        all_claims.extend([c.model_dump() for c in cl])
        
    logger.info("node_execution_completed", node="extraction", evidence_count=len(all_evidence), claims_count=len(all_claims))
    return {
        "current_agent": "extractor", 
        "evidence": all_evidence,
        "claims": all_claims,
        "progress": 0.4
    }


def claim_extraction_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="claim_extraction")
    # Passthrough since extraction_node did both
    return {"current_agent": "extractor", "progress": 0.5}


async def verification_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="verification", claims_count=len(state.get("claims", [])))
    llm = get_llm_provider()
    
    verifications = []
    contradictions = []
    
    evidence_pool = state.get("evidence", [])
    
    for claim in state.get("claims", []):
        v, c = await execute_verification_task(claim, evidence_pool, llm)
        verifications.append(v.model_dump())
        if c:
            contradictions.append(c.model_dump())
            
    logger.info("node_execution_completed", node="verification", verified_count=len(verifications), contradictions_count=len(contradictions))
    return {
        "current_agent": "verifier", 
        "verification_results": verifications,
        "contradictions": contradictions,
        "progress": 0.6
    }


def contradiction_detection_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="contradiction_detection")
    # Passthrough since verification_node did both
    return {"current_agent": "verifier", "progress": 0.65}


async def completeness_check_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="completeness_check")
    llm = get_llm_provider()
    
    iteration = state.get("iteration_count", 0)
    budget = ResearchBudget(max_iterations=3) # configurable later
    
    decision, stop_reason = await execute_completeness_check(
        query=state.get("user_query", ""),
        verifications=state.get("verification_results", []),
        contradictions=state.get("contradictions", []),
        iteration_count=iteration,
        budget=budget,
        llm=llm
    )
    
    # We must preserve existing tasks and append new ones because tasks is not Annotated with operator.add
    existing_tasks = state.get("tasks", [])
    new_tasks = []
    if not decision.is_complete and decision.follow_up_tasks:
        for t in decision.follow_up_tasks:
            t_dict = t.model_dump()
            t_dict["status"] = "pending"
            new_tasks.append(t_dict)
        updated_tasks = existing_tasks + new_tasks
    else:
        updated_tasks = existing_tasks
        
    logger.info("node_execution_completed", node="completeness_check", is_complete=decision.is_complete, new_tasks_count=len(new_tasks))
    return {
        "current_agent": "controller",
        "iteration_count": iteration + 1,
        "tasks": updated_tasks,
        "progress": 0.7 if not decision.is_complete else 0.8
    }


async def synthesis_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="synthesis")
    llm = get_llm_provider()
    
    synthesis = await execute_synthesis(
        query=state.get("user_query", ""),
        claims=state.get("claims", []),
        verifications=state.get("verification_results", []),
        contradictions=state.get("contradictions", []),
        llm=llm
    )
    
    logger.info("node_execution_completed", node="synthesis")
    return {
        "current_agent": "synthesizer", 
        "synthesis": synthesis.model_dump_json(),
        "progress": 0.85
    }


def human_approval_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="human_approval")
    # If this node executes, it means we are approved or continuing from interrupt
    return {"human_approval": True, "progress": 0.8}


async def report_generation_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="report_generation")
    llm = get_llm_provider()
    
    # We must deserialize the synthesis JSON back into the object for the reporter
    synth_dict = state.get("synthesis", "{}")
    import json
    try:
        if isinstance(synth_dict, str):
            synthesis = ResearchSynthesis(**json.loads(synth_dict))
        else:
            synthesis = ResearchSynthesis(**synth_dict)
    except Exception:
        # Fallback if empty or invalid
        synthesis = ResearchSynthesis(key_findings=[], patterns=[], agreements=[], disagreements=[], limitations=[], conclusions=[])
        
    markdown, citations, is_valid, correctness, completeness = await execute_report_generation(
        synthesis=synthesis,
        claims=state.get("claims", []),
        evidence=state.get("evidence", []),
        sources=state.get("sources", []),
        llm=llm
    )
    
    # errors uses operator.add reducer — only return newly generated errors
    new_errors = ["citation_validation_failed"] if not is_valid else []
        
    logger.info("node_execution_completed", node="report_generation", is_valid=is_valid, correctness=correctness)
    return {
        "current_agent": "reporter", 
        "report": markdown,
        "citations": citations,
        "citation_correctness": correctness,
        "citation_completeness": completeness,
        "errors": new_errors,
        "progress": 0.95
    }


def citation_validation_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="citation_validation")
    # Validation was handled inside execute_report_generation
    return {"current_agent": "reporter", "progress": 1.0}


def finalize_node(state: ResearchState) -> dict:
    logger.info("node_execution", node="finalize")
    return {"current_agent": "system", "progress": 1.0}
