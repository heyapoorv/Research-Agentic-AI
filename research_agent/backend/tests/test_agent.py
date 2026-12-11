"""
Tests for LangGraph Agent Runtime.
"""
import pytest
from unittest.mock import patch
from app.agent.graph import research_graph
from langgraph.checkpoint.memory import MemorySaver
from app.agent.planner import ResearchPlan, PlannerTask
from app.agent.controller import CompletenessDecision
from app.agent.synthesizer import ResearchSynthesis
from app.agent.reporter import FinalReport
from app.agent.researcher import SearchQueryList, SourceScore

@pytest.fixture(autouse=True)
def mock_llm_provider():
    with patch("app.agent.nodes.get_llm_provider") as mock_get:
        mock_provider = mock_get.return_value
        
        # Async mock for generate_structured
        async def mock_generate(request, schema, **kwargs):
            if schema == ResearchPlan:
                plan = ResearchPlan(
                    research_objective="Mock Objective",
                    subquestions=[],
                    required_information=[],
                    research_tasks=[PlannerTask(
                        task_id="t1", question="Q", objective="O", search_strategy="S",
                        source_requirements="SR", priority="high", dependencies=[], completion_criteria="C"
                    )],
                    source_requirements="mock",
                    source_diversity_requirements="mock",
                    completion_criteria="mock"
                )
                return plan, None
            elif schema == CompletenessDecision:
                return CompletenessDecision(is_complete=True, reasoning="Mock", follow_up_tasks=[]), None
            elif schema == ResearchSynthesis:
                return ResearchSynthesis(key_findings=[], patterns=[], agreements=[], disagreements=[], limitations=[], conclusions=[]), None
            elif schema == FinalReport:
                return FinalReport(markdown="Mock Report [1]"), None
            elif schema == SearchQueryList:
                return SearchQueryList(queries=["mock query"]), None
            elif schema == SourceScore:
                return SourceScore(authority=80, relevance=80, recency=80, primary_source=80, content_quality=80, total_score=80, reasoning="mock"), None
            elif schema == ExtractionResult:
                from app.agent.extractor import ExtractionResult, ExtractedEvidence, ExtractedClaim
                ev = ExtractedEvidence(evidence_id="e1", evidence_text="Mock evidence text", context="Mock context")
                cl = ExtractedClaim(claim_id="c1", claim_text="Mock claim text", claim_type="factual", importance="high", related_evidence_ids=["e1"])
                return ExtractionResult(evidence=[ev], claims=[cl]), None
            elif schema == LLMVerification:
                from app.agent.verifier import LLMVerification
                return LLMVerification(status="SUPPORTED", contradiction_type=None, reasoning="Mock reasoning"), None
            else:
                raise ValueError(f"Mock not implemented for schema {schema}")
            
        mock_provider.generate_structured = mock_generate
        yield mock_provider

def test_graph_compilation():
    """Verify the graph compiles and exposes the expected nodes."""
    nodes = research_graph.get_graph().nodes
    assert "planner" in nodes
    assert "synthesis" in nodes
    assert "human_approval" in nodes
    assert "finalize" in nodes


@pytest.mark.asyncio
async def test_graph_execution_with_interrupt():
    """
    Test that the graph runs until the interrupt boundary,
    allows inspection, and then can be resumed.
    """
    config = {"configurable": {"thread_id": "test_thread_1"}}
    
    initial_state = {
        "research_id": "req-123",
        "user_query": "What is Agentic AI?",
        "research_budget": 10.0,
        "tasks": [],
        "completed_tasks": [],
        "failed_tasks": [],
        "sources": [],
        "documents": [],
        "chunks": [],
        "claims": [],
        "evidence": [],
        "verification_results": [],
        "contradictions": [],
        "citations": [],
        "errors": [],
        "retry_count": 0,
        "human_approval": False
    }

    # 1. Run the graph until the interrupt_before="human_approval"
    events = []
    async for event in research_graph.astream(initial_state, config, stream_mode="values"):
        events.append(event)
    
    # Get the state at the interrupt
    state = research_graph.get_state(config)
    assert state.next == ("human_approval",)
    
    current_values = state.values
    # Check that upstream nodes executed
    assert current_values.get("current_agent") == "synthesizer"
    assert current_values.get("progress") >= 0.75
    assert "research_plan" in current_values
    
    # 2. Resume the graph by passing None (continue from current state)
    resume_events = []
    async for event in research_graph.astream(None, config, stream_mode="values"):
        resume_events.append(event)
        
    final_state = research_graph.get_state(config)
    assert not final_state.next  # Finished (reached END)
    assert final_state.values.get("current_agent") == "system"
    assert final_state.values.get("progress") == 1.0
    assert final_state.values.get("human_approval") is True
