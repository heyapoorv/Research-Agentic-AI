"""
Strongly Typed ResearchState for LangGraph execution.
"""
from typing import Any, Optional, Annotated
from typing_extensions import TypedDict
import operator


class ResearchTask(TypedDict):
    task_id: str
    description: str
    status: str  # pending, in_progress, completed, failed
    assigned_to: Optional[str]


class ResearchState(TypedDict):
    """The full state of the research platform."""
    # Inputs
    research_id: str
    user_query: str
    research_budget: float

    # Plans
    research_plan: str
    tasks: list[ResearchTask]
    
    # We use operator.add for lists that should be appended to by parallel nodes
    completed_tasks: Annotated[list[str], operator.add]
    failed_tasks: Annotated[list[str], operator.add]

    # Data Collections
    sources: Annotated[list[dict[str, Any]], operator.add]
    documents: Annotated[list[dict[str, Any]], operator.add]
    chunks: Annotated[list[dict[str, Any]], operator.add]
    claims: Annotated[list[dict[str, Any]], operator.add]
    evidence: Annotated[list[dict[str, Any]], operator.add]

    # Verification
    verification_results: Annotated[list[dict[str, Any]], operator.add]
    contradictions: Annotated[list[dict[str, Any]], operator.add]

    # Output
    synthesis: str
    report_outline: str
    report: str
    citations: Annotated[list[dict[str, Any]], operator.add]
    citation_correctness: float
    citation_completeness: float

    # Control Flags
    current_agent: str
    current_task: Optional[str]
    progress: float
    errors: Annotated[list[str], operator.add]
    retry_count: int
    iteration_count: int
    human_approval: bool
    revision_action: Optional[str]
