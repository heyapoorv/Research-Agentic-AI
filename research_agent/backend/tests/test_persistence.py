"""Tests for worker PostgreSQL persistence and MCP JSON unwrapping."""
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.models.enums import ReportStatus, RunStatus, TaskStatus
from app.models.user import User
from app.repositories import (
    AgentEventRepository,
    ClaimRepository,
    ReportRepository,
    ResearchProjectRepository,
    ResearchRunRepository,
    ResearchTaskRepository,
    SourceRepository,
)
from app.tools.mcp_client.http import HttpMCPClient
from app.workers.persistence import persist_run_snapshot, record_node_event


@pytest.mark.asyncio
async def test_persist_run_snapshot_awaiting_review_then_final(db_session):
    user = User(email="persist@example.com", hashed_password="x", full_name="Tester")
    db_session.add(user)
    await db_session.flush()

    proj = await ResearchProjectRepository(db_session).create_project(
        owner_id=user.id, title="Test Project"
    )
    run = await ResearchRunRepository(db_session).create_run(
        project_id=proj.id, query="Test query"
    )
    await db_session.commit()

    await record_node_event(
        db_session,
        run.id,
        "planner",
        {"current_agent": "planner", "progress": 0.1},
    )
    events = await AgentEventRepository(db_session).list_for_run(run.id)
    assert len(events) == 1
    assert events[0].node_name == "planner"

    snapshot_values = {
        "user_query": "Test query",
        "research_plan": "Investigate test query",
        "tasks": [{"task_id": "t1", "description": "Subtask 1", "status": "pending"}],
        "completed_tasks": ["t1"],
        "failed_tasks": [],
        "sources": [{"id": "s1", "url": "https://example.org/a", "title": "Source A", "score": 85}],
        "evidence": [{"evidence_id": "e1", "source_id": "s1", "evidence_text": "Fact A"}],
        "claims": [
            {
                "claim_id": "c1",
                "claim_text": "Claim A",
                "related_evidence_ids": ["e1"],
            }
        ],
        "verification_results": [
            {
                "verification_id": "v1",
                "claim_id": "c1",
                "status": "SUPPORTED",
                "confidence": 90.0,
                "reasoning": "Supported by Fact A",
            }
        ],
        "synthesis": '{"key_findings":[{"statement":"Finding 1","source_claim_ids":["c1"]}]}',
    }

    await persist_run_snapshot(
        db_session, run.id, snapshot_values, awaiting_review=True, final=False
    )

    updated_run = await ResearchRunRepository(db_session).get(run.id)
    assert updated_run.status == RunStatus.AWAITING_REVIEW

    tasks = await ResearchTaskRepository(db_session).list_for_run(run.id)
    assert len(tasks) == 1
    assert tasks[0].status == TaskStatus.COMPLETED

    sources = await SourceRepository(db_session).list_for_run(run.id)
    assert len(sources) == 1

    claims = await ClaimRepository(db_session).list_for_run(run.id)
    assert len(claims) == 1

    draft_report = await ReportRepository(db_session).get_by_run(run.id)
    assert draft_report is not None
    assert draft_report.status == ReportStatus.PENDING_REVIEW
    assert "Finding 1" in draft_report.executive_summary

    # Now persist final report + citations idempotently
    final_values = {
        **snapshot_values,
        "report": "# 1. Executive Summary\nClaim A [1].",
        "citations": [{"index": 1, "source_id": "s1", "url": "https://example.org/a", "title": "Source A"}],
        "citation_correctness": 1.0,
        "citation_completeness": 1.0,
    }
    await persist_run_snapshot(
        db_session, run.id, final_values, awaiting_review=False, final=True
    )

    completed_run = await ResearchRunRepository(db_session).get(run.id)
    assert completed_run.status == RunStatus.COMPLETED

    final_report = await ReportRepository(db_session).get_by_run(run.id)
    assert final_report.status == ReportStatus.PUBLISHED
    assert "Claim A [1]." in final_report.executive_summary
    cits = await ReportRepository(db_session).list_citations(final_report.id)
    assert len(cits) == 1


@pytest.mark.asyncio
async def test_http_mcp_client_unwraps_json_text_content():
    client = HttpMCPClient(base_url="http://mock-mcp", server_name="search-mcp")
    mock_resp = MagicMock(spec=httpx.Response)
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {
        "jsonrpc": "2.0",
        "result": [{"type": "text", "text": '{"query":"rag","results":[{"url":"https://a.com"}]}'}],
    }
    client._http.post = AsyncMock(return_value=mock_resp)

    data = await client.call_tool("search_web", {"query": "rag"})
    assert data["query"] == "rag"
    assert data["results"][0]["url"] == "https://a.com"
    await client.aclose()
