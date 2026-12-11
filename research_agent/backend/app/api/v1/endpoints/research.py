"""
Research routes — /api/v1/research

Routes are thin: they validate input, call the service, return the response.
Zero business logic lives here.
"""
from typing import Any, Optional

import structlog
from fastapi import APIRouter, Query, status
from fastapi.responses import StreamingResponse

from app.core.dependencies import CurrentUserID, DBSession, RateLimited
from app.core.exceptions import NotFoundError
from app.schemas.api import PaginatedMeta, PaginatedResponse
from app.schemas.claims import ClaimResponse, EvidenceResponse
from app.schemas.reports import ReportResponse
from app.schemas.research import (
    ResearchProjectCreate,
    ResearchProjectResponse,
    ResearchRunCreate,
    ResearchRunResponse,
    ResearchTaskResponse,
    ResearchApprovalRequest,
    ResearchRevisionRequest,
)
from app.schemas.sources import SourceResponse
from app.services.research_service import ResearchService

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/research", tags=["Research"])


# ── Project endpoints ────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=ResearchProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new research project",
)
async def create_project(
    body: ResearchProjectCreate,
    db: DBSession,
    user_id: CurrentUserID,
    _: RateLimited,
) -> ResearchProjectResponse:
    svc = ResearchService(db)
    return await svc.create_project(owner_id=user_id, data=body)


@router.get(
    "",
    response_model=list[ResearchProjectResponse],
    summary="List all research projects for the current user",
)
async def list_projects(
    db: DBSession,
    user_id: CurrentUserID,
) -> list[ResearchProjectResponse]:
    svc = ResearchService(db)
    return await svc.list_projects(owner_id=user_id)


@router.get(
    "/{research_id}",
    response_model=ResearchProjectResponse,
    summary="Get a research project by ID",
)
async def get_project(
    research_id: str,
    db: DBSession,
    user_id: CurrentUserID,
) -> ResearchProjectResponse:
    svc = ResearchService(db)
    return await svc.get_project(project_id=research_id, owner_id=user_id)


@router.delete(
    "/{research_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a research project",
)
async def delete_project(
    research_id: str,
    db: DBSession,
    user_id: CurrentUserID,
):
    svc = ResearchService(db)
    await svc.delete_project(project_id=research_id, owner_id=user_id)
    return None


# ── Run endpoints ────────────────────────────────────────────────────────────

@router.get(
    "/{research_id}/runs",
    response_model=list[ResearchRunResponse],
    summary="List all runs for a research project",
)
async def list_runs(
    research_id: str,
    db: DBSession,
    user_id: CurrentUserID,
) -> list[ResearchRunResponse]:
    svc = ResearchService(db)
    return await svc.list_runs(project_id=research_id, owner_id=user_id)


@router.post(
    "/{research_id}/runs",
    response_model=ResearchRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new research run (query) within a project",
)
async def create_run(
    research_id: str,
    body: ResearchRunCreate,
    db: DBSession,
    user_id: CurrentUserID,
    _: RateLimited,
) -> ResearchRunResponse:
    svc = ResearchService(db)
    return await svc.create_run(project_id=research_id, owner_id=user_id, data=body)


@router.post(
    "/{research_id}/runs/{run_id}/start",
    response_model=ResearchRunResponse,
    summary="Start autonomous research execution for a run",
)
async def start_run(
    research_id: str,
    run_id: str,
    db: DBSession,
    user_id: CurrentUserID,
    _: RateLimited,
) -> ResearchRunResponse:
    """
    Transitions the run from PENDING → PLANNING and enqueues the agent graph.
    The actual LangGraph execution is async; poll /status or subscribe to /events.
    """
    svc = ResearchService(db)
    return await svc.start_run(run_id=run_id, owner_id=user_id)


@router.get(
    "/{research_id}/runs/{run_id}/status",
    response_model=ResearchRunResponse,
    summary="Get current status of a research run",
)
async def get_run_status(
    research_id: str,
    run_id: str,
    db: DBSession,
    user_id: CurrentUserID,
) -> ResearchRunResponse:
    svc = ResearchService(db)
    return await svc.get_run_status(run_id=run_id, owner_id=user_id)


@router.get(
    "/{research_id}/runs/{run_id}/sources",
    response_model=list[SourceResponse],
    summary="List sources collected during a run",
)
async def list_sources(
    research_id: str,
    run_id: str,
    db: DBSession,
    user_id: CurrentUserID,
) -> list[SourceResponse]:
    svc = ResearchService(db)
    return await svc.list_sources(run_id=run_id, owner_id=user_id)


@router.get(
    "/{research_id}/runs/{run_id}/claims",
    response_model=list[ClaimResponse],
    summary="List claims extracted during a run",
)
async def list_claims(
    research_id: str,
    run_id: str,
    db: DBSession,
    user_id: CurrentUserID,
) -> list[ClaimResponse]:
    svc = ResearchService(db)
    return await svc.list_claims(run_id=run_id, owner_id=user_id)


@router.get(
    "/{research_id}/runs/{run_id}/tasks",
    response_model=list[ResearchTaskResponse],
    summary="List research sub-tasks planned for a run",
)
async def list_tasks(
    research_id: str,
    run_id: str,
    db: DBSession,
    user_id: CurrentUserID,
) -> list[ResearchTaskResponse]:
    svc = ResearchService(db)
    return await svc.list_tasks(run_id=run_id, owner_id=user_id)


@router.get(
    "/{research_id}/runs/{run_id}/report",
    response_model=ReportResponse,
    summary="Get the generated report for a completed run",
)
async def get_report(
    research_id: str,
    run_id: str,
    db: DBSession,
    user_id: CurrentUserID,
) -> ReportResponse:
    svc = ResearchService(db)
    return await svc.get_report(run_id=run_id, owner_id=user_id)


from app.core.dependencies import require_researcher
from fastapi import Depends

@router.post(
    "/{research_id}/runs/{run_id}/approve",
    response_model=ResearchRunResponse,
    summary="Approve a research run (Human-in-the-loop)",
)
async def approve_run(
    research_id: str,
    run_id: str,
    body: ResearchApprovalRequest,
    db: DBSession,
    user = Depends(require_researcher),
) -> ResearchRunResponse:
    svc = ResearchService(db)
    return await svc.approve_run(run_id=run_id, owner_id=user.id, data=body)


@router.post(
    "/{research_id}/runs/{run_id}/revise",
    response_model=ResearchRunResponse,
    summary="Request revision for a research run (Human-in-the-loop)",
)
async def revise_run(
    research_id: str,
    run_id: str,
    body: ResearchRevisionRequest,
    db: DBSession,
    user = Depends(require_researcher),
) -> ResearchRunResponse:
    svc = ResearchService(db)
    return await svc.revise_run(run_id=run_id, owner_id=user.id, data=body)


@router.post(
    "/{research_id}/runs/{run_id}/cancel",
    response_model=ResearchRunResponse,
    summary="Cancel a research run",
)
async def cancel_run(
    research_id: str,
    run_id: str,
    db: DBSession,
    user_id: CurrentUserID,
) -> ResearchRunResponse:
    svc = ResearchService(db)
    return await svc.cancel_run(run_id=run_id, owner_id=user_id)


from app.core.dependencies import OptionalUserID

@router.get(
    "/{research_id}/runs/{run_id}/events",
    summary="Stream agent execution events for a run (SSE)",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Server-Sent Events stream of agent progress",
            "content": {"text/event-stream": {}},
        }
    },
)
async def stream_events(
    research_id: str,
    run_id: str,
    db: DBSession,
    user_id: OptionalUserID,
    token: Optional[str] = Query(default=None),
) -> StreamingResponse:
    """
    Stream agent execution events via SSE.
    Accepts token as query param because EventSource API cannot set custom headers.
    """
    # If Authorization header didn't resolve user_id but token was passed as query param, resolve it
    if not user_id and token:
        import jwt
        from app.core.config import settings
        from app.core.security import ALGORITHM
        try:
            payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
            user_id = payload.get("sub")
        except Exception:
            pass

    svc = ResearchService(db)
    events = await svc.list_agent_events(run_id=run_id, owner_id=user_id)

    async def event_generator():
        import json
        import asyncio
        import redis.asyncio as redis
        from app.core.config import settings
        
        # First yield all historical events to get the frontend up to speed
        for event in events:
            yield f"data: {json.dumps(event)}\n\n"
            
        # Then subscribe to live updates if Redis is available
        try:
            redis_client = redis.from_url(settings.redis_url, socket_connect_timeout=1.0)
            pubsub = redis_client.pubsub()
            await pubsub.subscribe(f"research_events:{run_id}")
            
            try:
                while True:
                    message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    if message is not None:
                        # Pass the raw JSON string directly to SSE
                        data_str = message["data"].decode("utf-8")
                        yield f"data: {data_str}\n\n"
                    
                    # Ping client to keep connection alive
                    yield ": keepalive\n\n"
                    await asyncio.sleep(1)
            except asyncio.CancelledError:
                pass
            finally:
                await pubsub.unsubscribe()
                await redis_client.aclose()
        except Exception:
            # Fallback for when Redis is unavailable (e.g. testing / offline)
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache", 
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        },
    )
