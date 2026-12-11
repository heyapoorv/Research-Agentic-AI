"""
ResearchService — application service layer.

Coordinates repository access.
Contains ALL business logic for research operations.
Routes call methods here; they do NOT touch repos or models directly.
"""
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, StateError
from app.models.enums import RunStatus, AgentEventType, ReportStatus
from app.repositories import (
    AgentEventRepository,
    ClaimRepository,
    EvidenceRepository,
    ResearchProjectRepository,
    ResearchRunRepository,
    ResearchTaskRepository,
    ReportRepository,
    SourceRepository,
)
from app.schemas.research import (
    ResearchProjectCreate,
    ResearchProjectResponse,
    ResearchRunCreate,
    ResearchRunResponse,
    ResearchTaskResponse,
    ResearchApprovalRequest,
    ResearchRevisionRequest,
)
from app.schemas.claims import ClaimResponse, EvidenceResponse, VerificationResponse
from app.schemas.reports import ReportResponse
from app.schemas.sources import SourceResponse

logger = structlog.get_logger(__name__)

# Statuses that allow a new run to be started
_TERMINAL_STATUSES = {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED}
_ACTIVE_STATUSES = {
    RunStatus.PLANNING, RunStatus.RESEARCHING, RunStatus.VERIFYING,
    RunStatus.SYNTHESIZING, RunStatus.REPORTING, RunStatus.AWAITING_REVIEW,
}


class ResearchService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._projects = ResearchProjectRepository(session)
        self._runs = ResearchRunRepository(session)
        self._tasks = ResearchTaskRepository(session)
        self._sources = SourceRepository(session)
        self._claims = ClaimRepository(session)
        self._evidence = EvidenceRepository(session)
        self._reports = ReportRepository(session)
        self._events = AgentEventRepository(session)

    # ── Projects ────────────────────────────────────────────────────────────

    async def create_project(
        self, owner_id: str, data: ResearchProjectCreate
    ) -> ResearchProjectResponse:
        project = await self._projects.create_project(
            owner_id=owner_id,
            title=data.title,
            description=data.description,
        )
        logger.info("project_created", project_id=project.id, owner_id=owner_id)
        return ResearchProjectResponse.model_validate(project)

    async def get_project(self, project_id: str, owner_id: str) -> ResearchProjectResponse:
        project = await self._projects.get(project_id)
        if not project:
            raise NotFoundError(f"Project '{project_id}' not found.")
        if project.owner_id != owner_id:
            raise NotFoundError(f"Project '{project_id}' not found.")
        return ResearchProjectResponse.model_validate(project)

    async def delete_project(self, project_id: str, owner_id: str) -> None:
        project = await self._projects.get(project_id)
        if not project or project.owner_id != owner_id:
            raise NotFoundError(f"Project '{project_id}' not found.")
            
        # Delete vectors for all associated runs
        from app.retrieval.repository import VectorRepository
        from app.retrieval.qdrant import get_qdrant_client
        from app.retrieval.embeddings import SentenceTransformerProvider
        from app.core.config import settings
        
        try:
            qdrant_client = await get_qdrant_client(settings.qdrant_url)
            embedder = SentenceTransformerProvider()
            vector_repo = VectorRepository(qdrant_client, settings.qdrant_collection, embedder)
            
            runs = await self._runs.list_for_project(project_id)
            for run in runs:
                await vector_repo.delete_research_vectors(run.id)
        except Exception as e:
            logger.warning("failed_to_delete_qdrant_vectors", error=str(e), project_id=project_id)
            
        await self._projects.delete(project)
        logger.info("project_deleted", project_id=project_id, owner_id=owner_id)

    async def list_projects(self, owner_id: str) -> list[ResearchProjectResponse]:
        projects = await self._projects.list_for_owner(owner_id)
        return [ResearchProjectResponse.model_validate(p) for p in projects]

    # ── Runs ────────────────────────────────────────────────────────────────

    async def create_run(
        self, project_id: str, owner_id: str, data: ResearchRunCreate
    ) -> ResearchRunResponse:
        # Ensure project exists and belongs to user
        await self.get_project(project_id, owner_id)

        run = await self._runs.create_run(project_id=project_id, query=data.query)
        logger.info("run_created", run_id=run.id, project_id=project_id)
        return ResearchRunResponse.model_validate(run)

    async def get_run(self, run_id: str, owner_id: str) -> ResearchRunResponse:
        run = await self._get_run_or_404(run_id, owner_id)
        return ResearchRunResponse.model_validate(run)

    async def list_runs(self, project_id: str, owner_id: str) -> list[ResearchRunResponse]:
        """List all runs for a project, ordered by most recent first."""
        await self.get_project(project_id, owner_id)  # ownership check
        runs = await self._runs.list_for_project(project_id)
        return [ResearchRunResponse.model_validate(r) for r in sorted(runs, key=lambda r: r.created_at, reverse=True)]

    async def start_run(self, run_id: str, owner_id: str) -> ResearchRunResponse:
        """
        Transitions a run from PENDING → PLANNING.
        In later phases, this will enqueue a LangGraph execution task.
        """
        run = await self._get_run_or_404(run_id, owner_id)

        if run.status != RunStatus.PENDING:
            if run.status in _ACTIVE_STATUSES:
                raise ConflictError(
                    f"Run '{run_id}' is already active (status: {run.status.value})."
                )
            raise StateError(
                f"Run '{run_id}' cannot be started from status '{run.status.value}'."
            )

        updated = await self._runs.update_status(run_id, RunStatus.PLANNING)
        logger.info("run_started", run_id=run_id, new_status=RunStatus.PLANNING.value)
        
        # Enqueue LangGraph execution to worker
        from app.workers.research_tasks import enqueue_research_run
        enqueue_research_run(run_id)
        
        return ResearchRunResponse.model_validate(updated)

    async def get_run_status(self, run_id: str, owner_id: str) -> ResearchRunResponse:
        return await self.get_run(run_id, owner_id)

    # ── Sub-resources ────────────────────────────────────────────────────────

    async def list_sources(self, run_id: str, owner_id: str) -> list[SourceResponse]:
        await self._get_run_or_404(run_id, owner_id)
        sources = await self._sources.list_for_run(run_id)
        return [SourceResponse.model_validate(s) for s in sources]

    async def list_claims(self, run_id: str, owner_id: str) -> list[ClaimResponse]:
        await self._get_run_or_404(run_id, owner_id)
        claims = await self._claims.list_for_run(run_id)
        return [ClaimResponse.model_validate(c) for c in claims]

    async def list_tasks(self, run_id: str, owner_id: str) -> list[ResearchTaskResponse]:
        await self._get_run_or_404(run_id, owner_id)
        tasks = await self._tasks.list_for_run(run_id)
        return [ResearchTaskResponse.model_validate(t) for t in tasks]

    async def get_report(self, run_id: str, owner_id: str) -> ReportResponse:
        await self._get_run_or_404(run_id, owner_id)
        report = await self._reports.get_by_run(run_id)
        if not report:
            raise NotFoundError(f"No report found for run '{run_id}'.")
        return ReportResponse.model_validate(report)

    async def list_agent_events(self, run_id: str, owner_id: str) -> list[dict]:
        await self._get_run_or_404(run_id, owner_id)
        events = await self._events.list_for_run(run_id)
        return [
            {
                "id": e.id,
                "agent_name": e.agent_name,
                "event_type": e.event_type.value,
                "node_name": e.node_name,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ]

    async def approve_run(self, run_id: str, owner_id: str, data: "ResearchApprovalRequest") -> ResearchRunResponse:
        import json
        run = await self._get_run_or_404(run_id, owner_id)
        if run.status != RunStatus.AWAITING_REVIEW:
            raise StateError(f"Run '{run_id}' is not awaiting review.")
            
        # Log event
        await self._events.create_event(
            run_id=run_id,
            agent_name="human",
            event_type=AgentEventType.HUMAN_INTERVENTION,
            node_name="human_approval",
            payload_json=json.dumps({"decision": "approve", "notes": data.notes}),
        )
        
        # Update Report if it exists
        report = await self._reports.get_by_run(run_id)
        if report:
            report.approval_decision = "approve"
            report.reviewer_notes = data.notes
            report.status = ReportStatus.APPROVED
            self._session.add(report)
            await self._session.commit()
            
        # Update run status
        updated = await self._runs.update_status(run_id, RunStatus.REPORTING)
        
        # Update LangGraph state using Postgres Checkpointer
        from app.core.config import settings
        from psycopg_pool import AsyncConnectionPool
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from app.agent.graph import build_research_graph
        
        dsn = settings.database_url.replace("postgresql+asyncpg", "postgresql")
        async with AsyncConnectionPool(
            dsn,
            max_size=2,
            kwargs={"autocommit": True, "prepare_threshold": 0},
        ) as pool:
            checkpointer = AsyncPostgresSaver(pool)
            await checkpointer.setup()
            graph = build_research_graph(checkpointer=checkpointer)
            config = {"configurable": {"thread_id": run_id}}
            await graph.aupdate_state(config, {"human_approval": True}, as_node="human_approval")
            
        # Enqueue job to resume execution
        from app.workers.research_tasks import enqueue_research_run
        enqueue_research_run(run_id, is_resume=True)
        
        return ResearchRunResponse.model_validate(updated)

    async def revise_run(self, run_id: str, owner_id: str, data: "ResearchRevisionRequest") -> ResearchRunResponse:
        import json
        import uuid
        from app.models.enums import HumanReviewDecision

        run = await self._get_run_or_404(run_id, owner_id)
        if run.status != RunStatus.AWAITING_REVIEW:
            raise StateError(f"Run '{run_id}' is not awaiting review.")
            
        # Log event
        await self._events.create_event(
            run_id=run_id,
            agent_name="human",
            event_type=AgentEventType.HUMAN_INTERVENTION,
            node_name="human_approval",
            payload_json=json.dumps({
                "decision": data.decision.value,
                "notes": data.notes,
                "new_scope": data.new_scope_query,
            }),
        )
        
        report = await self._reports.get_by_run(run_id)
        if report:
            report.approval_decision = data.decision.value
            report.reviewer_notes = data.notes
            report.status = (
                ReportStatus.REJECTED
                if data.decision == HumanReviewDecision.REJECT
                else ReportStatus.REVISED
            )
            self._session.add(report)
            await self._session.commit()

        if data.decision == HumanReviewDecision.REJECT:
            updated = await self._runs.update_status(run_id, RunStatus.CANCELLED)
            return ResearchRunResponse.model_validate(updated)
            
        updated = await self._runs.update_status(run_id, RunStatus.PLANNING)
        
        # Update LangGraph state using Postgres checkpointer
        from app.core.config import settings
        from psycopg_pool import AsyncConnectionPool
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from app.agent.graph import build_research_graph
        
        dsn = settings.database_url.replace("postgresql+asyncpg", "postgresql")
        async with AsyncConnectionPool(
            dsn,
            max_size=2,
            kwargs={"autocommit": True, "prepare_threshold": 0},
        ) as pool:
            checkpointer = AsyncPostgresSaver(pool)
            await checkpointer.setup()
            graph = build_research_graph(checkpointer=checkpointer)
            config = {"configurable": {"thread_id": run_id}}

            state_update: dict = {
                "human_approval": False,
                "revision_action": data.decision.value,
            }
            if data.decision == HumanReviewDecision.MODIFY_SCOPE and data.new_scope_query:
                state_update["user_query"] = data.new_scope_query
            elif data.notes:
                current_state = await graph.aget_state(config)
                existing_tasks = list((current_state.values or {}).get("tasks", []))
                existing_tasks.append({
                    "task_id": f"rev_{uuid.uuid4().hex[:8]}",
                    "description": f"Address reviewer feedback: {data.notes}",
                    "status": "pending",
                    "assigned_to": None,
                })
                state_update["tasks"] = existing_tasks

            await graph.aupdate_state(config, state_update, as_node="human_approval")
            
        # Enqueue job to resume execution
        from app.workers.research_tasks import enqueue_research_run
        enqueue_research_run(run_id, is_resume=True)
        
        return ResearchRunResponse.model_validate(updated)

    async def cancel_run(self, run_id: str, owner_id: str) -> ResearchRunResponse:
        run = await self._get_run_or_404(run_id, owner_id)
        if run.status in _TERMINAL_STATUSES:
            raise StateError(f"Run '{run_id}' is already in a terminal state ({run.status.value}).")
            
        from app.workers.research_tasks import cancel_research_run
        cancel_research_run(run_id)
        
        updated = await self._runs.update_status(run_id, RunStatus.CANCELLED)
        logger.info("run_cancelled", run_id=run_id)
        return ResearchRunResponse.model_validate(updated)

    # ── Internal helpers ─────────────────────────────────────────────────────

    async def _get_run_or_404(self, run_id: str, owner_id: str):
        run = await self._runs.get(run_id)
        if not run:
            raise NotFoundError(f"Research run '{run_id}' not found.")
        # Verify ownership through the project
        project = await self._projects.get(run.project_id)
        if not project or project.owner_id != owner_id:
            raise NotFoundError(f"Research run '{run_id}' not found.")
        return run
