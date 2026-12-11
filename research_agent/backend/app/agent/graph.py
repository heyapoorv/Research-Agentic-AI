"""
LangGraph execution graph for the Research Platform.
"""
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Send
import structlog

logger = structlog.get_logger(__name__)

from .state import ResearchState
from .nodes import (
    initialize_node,
    planner_node,
    task_dispatcher_node,
    research_node,
    extraction_node,
    claim_extraction_node,
    verification_node,
    contradiction_detection_node,
    completeness_check_node,
    synthesis_node,
    human_approval_node,
    report_generation_node,
    citation_validation_node,
    finalize_node,
)


def build_research_graph(checkpointer=None) -> StateGraph:
    """Build and compile the LangGraph for the research lifecycle."""
    workflow = StateGraph(ResearchState)

    # 1. Add Nodes
    workflow.add_node("initialize", initialize_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("task_dispatcher", task_dispatcher_node)
    workflow.add_node("research", research_node)
    workflow.add_node("extraction", extraction_node)
    workflow.add_node("claim_extraction", claim_extraction_node)
    workflow.add_node("verification", verification_node)
    workflow.add_node("contradiction_detection", contradiction_detection_node)
    workflow.add_node("completeness_check", completeness_check_node)
    workflow.add_node("synthesis", synthesis_node)
    workflow.add_node("human_approval", human_approval_node)
    workflow.add_node("report_generation", report_generation_node)
    workflow.add_node("citation_validation", citation_validation_node)
    workflow.add_node("finalize", finalize_node)

    # 2. Define Conditional Edges for Parallel Mapping & Control Loop
    def dispatch_tasks(state: ResearchState):
        completed_ids = set(state.get("completed_tasks", [])) | set(state.get("failed_tasks", []))
        pending = [t for t in state.get("tasks", []) if t.get("task_id") not in completed_ids and t.get("status") == "pending"]
        if not pending:
            logger.info("edge_transition", source="task_dispatcher", target="extraction", reason="no_pending_tasks")
            return "extraction"
        logger.info("edge_transition", source="task_dispatcher", target="research", reason="pending_tasks", count=len(pending))
        return [Send("research", t) for t in pending]

    def loop_or_synthesis(state: ResearchState):
        completed_ids = set(state.get("completed_tasks", [])) | set(state.get("failed_tasks", []))
        pending = [t for t in state.get("tasks", []) if t.get("task_id") not in completed_ids and t.get("status") == "pending"]
        if pending:
            logger.info("edge_transition", source="completeness_check", target="task_dispatcher", reason="pending_tasks", count=len(pending))
            return "task_dispatcher"
        logger.info("edge_transition", source="completeness_check", target="synthesis", reason="no_pending_tasks")
        return "synthesis"

    # 3. Add Edges
    workflow.set_entry_point("initialize")
    workflow.add_edge("initialize", "planner")
    workflow.add_edge("planner", "task_dispatcher")
    workflow.add_conditional_edges("task_dispatcher", dispatch_tasks, ["research", "extraction"])
    workflow.add_edge("research", "extraction")
    workflow.add_edge("extraction", "claim_extraction")
    workflow.add_edge("claim_extraction", "verification")
    workflow.add_edge("verification", "contradiction_detection")
    workflow.add_edge("contradiction_detection", "completeness_check")
    workflow.add_conditional_edges("completeness_check", loop_or_synthesis)
    def post_approval_routing(state: ResearchState):
        if state.get("human_approval"):
            logger.info("edge_transition", source="human_approval", target="report_generation", reason="approved")
            return "report_generation"
        action = state.get("revision_action")
        if action == "modify_scope":
            logger.info("edge_transition", source="human_approval", target="planner", reason="revision_action_modify_scope")
            return "planner"
        logger.info("edge_transition", source="human_approval", target="task_dispatcher", reason="revision_action_add_tasks")
        return "task_dispatcher"

    workflow.add_edge("synthesis", "human_approval")
    workflow.add_conditional_edges("human_approval", post_approval_routing)
    workflow.add_edge("report_generation", "citation_validation")
    workflow.add_edge("citation_validation", "finalize")
    workflow.add_edge("finalize", END)

    # 3. Setup Checkpointer
    if checkpointer is None:
        checkpointer = MemorySaver()

    # 4. Compile with interrupt boundary
    app = workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=["human_approval"],
    )

    return app

# Singleton compiled graph (defaulting to MemorySaver for easy imports, but worker/api should inject Postgres checkpointer)
research_graph = build_research_graph()
