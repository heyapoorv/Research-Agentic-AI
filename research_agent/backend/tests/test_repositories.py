"""
Tests for the repository layer.
Uses SQLite in-memory DB — no live PostgreSQL required.
"""
import pytest

from app.models.enums import ClaimStatus, RunStatus, VerificationStatus
from app.repositories import (
    ClaimRepository,
    EvidenceRepository,
    ResearchProjectRepository,
    ResearchRunRepository,
    ResearchTaskRepository,
    SourceRepository,
    UserRepository,
    ReportRepository,
    AgentEventRepository,
    ToolCallRepository,
    AuditLogRepository,
)
from app.models.enums import AgentEventType, SourceType


@pytest.mark.asyncio
async def test_create_and_get_user(db_session):
    repo = UserRepository(db_session)
    user = await repo.create_user(
        email="test@example.com",
        hashed_password="hashed123",
        full_name="Test User",
    )
    assert user.id is not None
    assert user.email == "test@example.com"

    fetched = await repo.get(user.id)
    assert fetched is not None
    assert fetched.email == "test@example.com"


@pytest.mark.asyncio
async def test_get_user_by_email(db_session):
    repo = UserRepository(db_session)
    await repo.create_user(email="unique@test.com", hashed_password="x")
    user = await repo.get_by_email("unique@test.com")
    assert user is not None
    assert user.email == "unique@test.com"

    missing = await repo.get_by_email("nobody@test.com")
    assert missing is None


@pytest.mark.asyncio
async def test_research_project_lifecycle(db_session):
    user_repo = UserRepository(db_session)
    project_repo = ResearchProjectRepository(db_session)

    user = await user_repo.create_user(email="owner@test.com", hashed_password="y")
    project = await project_repo.create_project(
        owner_id=user.id, title="AI Safety Research"
    )
    assert project.id is not None

    projects = await project_repo.list_for_owner(user.id)
    assert len(projects) == 1
    assert projects[0].title == "AI Safety Research"


@pytest.mark.asyncio
async def test_research_run_status_update(db_session):
    user_repo = UserRepository(db_session)
    project_repo = ResearchProjectRepository(db_session)
    run_repo = ResearchRunRepository(db_session)

    user = await user_repo.create_user(email="runner@test.com", hashed_password="y")
    project = await project_repo.create_project(owner_id=user.id, title="Test Project")
    run = await run_repo.create_run(project_id=project.id, query="What is LangGraph?")

    assert run.status == RunStatus.PENDING

    updated = await run_repo.update_status(run.id, RunStatus.RESEARCHING)
    assert updated is not None
    assert updated.status == RunStatus.RESEARCHING


@pytest.mark.asyncio
async def test_claim_evidence_traceability(db_session):
    """
    Core data integrity test: verify a claim can be linked to evidence
    which references a source (the full traceability chain).
    """
    user_repo = UserRepository(db_session)
    project_repo = ResearchProjectRepository(db_session)
    run_repo = ResearchRunRepository(db_session)
    source_repo = SourceRepository(db_session)
    claim_repo = ClaimRepository(db_session)
    evidence_repo = EvidenceRepository(db_session)

    # Setup
    user = await user_repo.create_user(email="trace@test.com", hashed_password="y")
    project = await project_repo.create_project(owner_id=user.id, title="Trace Test")
    run = await run_repo.create_run(project_id=project.id, query="test query")

    # Source
    source = await source_repo.create_source(
        run_id=run.id,
        url="https://example.com/article",
        source_type=SourceType.WEB,
        domain="example.com",
    )

    # Evidence extracted from source
    evidence = await evidence_repo.create_evidence(
        source_id=source.id,
        text="LangGraph enables stateful multi-agent orchestration.",
        relevance_score=0.95,
    )

    # Claim
    claim = await claim_repo.create_claim(
        run_id=run.id,
        text="LangGraph is a framework for multi-agent orchestration.",
    )

    # Link evidence to claim
    link = await evidence_repo.link_to_claim(
        claim_id=claim.id, evidence_id=evidence.id, supports=True
    )

    assert link.claim_id == claim.id
    assert link.evidence_id == evidence.id
    assert link.supports is True

    # Trace: claim → evidence → source
    assert evidence.source_id == source.id
    assert source.run_id == run.id


@pytest.mark.asyncio
async def test_report_and_citations(db_session):
    user_repo = UserRepository(db_session)
    project_repo = ResearchProjectRepository(db_session)
    run_repo = ResearchRunRepository(db_session)
    source_repo = SourceRepository(db_session)
    claim_repo = ClaimRepository(db_session)
    report_repo = ReportRepository(db_session)

    user = await user_repo.create_user(email="report@test.com", hashed_password="y")
    project = await project_repo.create_project(owner_id=user.id, title="Report Test")
    run = await run_repo.create_run(project_id=project.id, query="test query")
    source = await source_repo.create_source(run_id=run.id, url="https://example.com", source_type=SourceType.WEB)
    claim = await claim_repo.create_claim(run_id=run.id, text="Test claim")

    report = await report_repo.create_report(run_id=run.id, title="Test Report")
    section = await report_repo.add_section(
        report_id=report.id,
        section_key="findings",
        title="Key Findings",
        content="The research found...",
        section_order=1,
    )
    citation = await report_repo.add_citation(
        report_id=report.id,
        claim_id=claim.id,
        source_id=source.id,
        formatted_citation="Example.com (2026). Test article.",
    )

    assert section.report_id == report.id
    assert citation.claim_id == claim.id
    assert citation.source_id == source.id


@pytest.mark.asyncio
async def test_agent_event_and_tool_call_tracing(db_session):
    user_repo = UserRepository(db_session)
    project_repo = ResearchProjectRepository(db_session)
    run_repo = ResearchRunRepository(db_session)
    event_repo = AgentEventRepository(db_session)
    tool_repo = ToolCallRepository(db_session)
    audit_repo = AuditLogRepository(db_session)

    user = await user_repo.create_user(email="tracer@test.com", hashed_password="y")
    project = await project_repo.create_project(owner_id=user.id, title="Trace Project")
    run = await run_repo.create_run(project_id=project.id, query="agent trace test")

    event = await event_repo.create_event(
        run_id=run.id,
        agent_name="planner_agent",
        event_type=AgentEventType.TOOL_CALL,
        node_name="planner_node",
    )
    tool_call = await tool_repo.create_tool_call(
        agent_event_id=event.id,
        tool_name="web_search",
        mcp_server="search_mcp",
        input_json='{"query": "test"}',
    )
    completed = await tool_repo.mark_complete(
        tool_call.id,
        output_json='{"results": []}',
        latency_ms=342,
    )

    assert completed is not None
    assert completed.latency_ms == 342

    audit = await audit_repo.log(
        action="report_approved",
        user_id=user.id,
        resource_type="report",
        resource_id="some-uuid",
    )
    assert audit.action == "report_approved"
