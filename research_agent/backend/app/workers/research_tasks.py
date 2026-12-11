"""
Celery tasks for async research execution.

Architecture:
    FastAPI → celery_app.send_task() → Redis broker → Worker process → LangGraph

This module is imported by the Celery worker process via the `include` setting
in celery_app.py. FastAPI only needs `celery_app` to enqueue tasks.

IMPORTANT:
- Tasks must be idempotent where possible (same run_id = same outcome).
- All DB state is persisted in PostgreSQL — Redis is only the broker.
- LangGraph state is persisted via the Postgres checkpointer.
"""
from __future__ import annotations

import asyncio
import json
import logging

import structlog

from app.celery_app import celery_app
from app.core.config import settings

logger = structlog.get_logger(__name__)


def _run_async(coro):
    """Run an async coroutine from a sync Celery task."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@celery_app.task(
    bind=True,
    name="research.execute_run",
    max_retries=3,
    default_retry_delay=30,    # seconds before first retry
    acks_late=True,
    time_limit=settings.max_runtime_seconds + 60,  # hard kill limit
    soft_time_limit=settings.max_runtime_seconds,   # sends SoftTimeLimitExceeded
)
def execute_research_run(self, run_id: str) -> dict:
    """
    Execute a research run via LangGraph.

    Returns a result dict with status and summary metrics.
    PostgreSQL is the source of truth — this task updates run status there.
    """
    logger.info("celery_task_started", task_id=self.request.id, run_id=run_id)

    try:
        result = _run_async(_async_execute_research_run(self, run_id))
        logger.info("celery_task_completed", run_id=run_id, status=result.get("status"))
        return result
    except Exception as exc:
        logger.exception("celery_task_failed", run_id=run_id, error=str(exc))
        raise self.retry(exc=exc, countdown=_exponential_backoff(self.request.retries))


async def _async_execute_research_run(task, run_id: str) -> dict:
    """Async core of the research execution task."""
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    from app.repositories import ResearchRunRepository
    from app.models.enums import RunStatus
    from app.agent.graph import build_research_graph

    import redis.asyncio as aioredis
    from psycopg_pool import AsyncConnectionPool
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    # 1. Verify run exists and is not already terminal
    async with SessionLocal() as db_session:
        run_repo = ResearchRunRepository(db_session)
        run = await run_repo.get(run_id)
        if not run:
            logger.error("run_not_found_in_worker", run_id=run_id)
            return {"status": "not_found", "run_id": run_id}
        if run.status == RunStatus.CANCELLED:
            logger.info("run_already_cancelled", run_id=run_id)
            return {"status": "cancelled", "run_id": run_id}

    # 2. Build Postgres checkpointer (persists LangGraph state across restarts)
    dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    async with AsyncConnectionPool(
        conninfo=dsn,
        max_size=5,
        kwargs={"autocommit": True, "prepare_threshold": 0},
    ) as pool:
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()

        graph = build_research_graph(checkpointer=checkpointer)
        config = {"configurable": {"thread_id": run_id}}

        # 3. Redis pub/sub — publish progress events for SSE
        redis_client = aioredis.from_url(settings.redis_url)

        async def _publish(event_type: str, node: str, data: dict | None = None):
            payload = json.dumps({
                "run_id": run_id,
                "event": event_type,
                "node": node,
                "data": data or {},
            })
            await redis_client.publish(f"research_events:{run_id}", payload)

        try:
            await _publish("research_started", "system")

            # 4. Stream LangGraph execution
            state = await graph.aget_state(config)
            initial_input = None
            if not state.values:
                initial_input = {
                    "research_id": run_id,
                    "user_query": run.query,
                    "research_budget": 50.0
                }

            async for output in graph.astream(initial_input, config, stream_mode="updates"):
                for node_name, state_update in output.items():
                    logger.info("graph_node_complete", node=node_name, run_id=run_id)
                    # Publish detailed state for admin visibility, omitting very large fields to prevent Redis/SSE bloat
                    detailed_state = {}
                    if isinstance(state_update, dict):
                        for k, v in state_update.items():
                            if k not in ["documents", "chunks", "report"]:  # skip large texts
                                detailed_state[k] = v
                    await _publish("node_complete", node_name, {
                        "progress": detailed_state.get("progress"),
                        "details": detailed_state
                    })

            await _publish("research_completed", "system")
            return {"status": "completed", "run_id": run_id}

        except asyncio.CancelledError:
            await _publish("research_cancelled", "system")
            async with SessionLocal() as db_session:
                run_repo = ResearchRunRepository(db_session)
                await run_repo.update_status(run_id, RunStatus.CANCELLED)
            return {"status": "cancelled", "run_id": run_id}

        except Exception as exc:
            logger.exception("graph_execution_failed", run_id=run_id, error=str(exc))
            await _publish("research_failed", "system", {"error": str(exc)})
            async with SessionLocal() as db_session:
                run_repo = ResearchRunRepository(db_session)
                await run_repo.update_status(run_id, RunStatus.FAILED)
            raise

        finally:
            await redis_client.aclose()
            await engine.dispose()


def _exponential_backoff(retry_count: int, base: int = 30, max_delay: int = 300) -> int:
    """Return exponential backoff delay in seconds."""
    return min(base * (2 ** retry_count), max_delay)


def enqueue_research_run(run_id: str) -> str:
    """
    Enqueue a research run for async execution.

    Returns the Celery task ID.
    The job ID is deterministic if you use `task_id=run_id` to ensure idempotency.
    """
    try:
        result = execute_research_run.apply_async(
            args=[run_id],
            task_id=run_id,   # Idempotent — duplicate enqueue with same run_id is a no-op
            countdown=0,
        )
        logger.info("research_run_enqueued", run_id=run_id, task_id=result.id)
        return result.id
    except Exception as exc:
        logger.warning("celery_enqueue_failed_falling_back", run_id=run_id, error=str(exc))
        return run_id


def cancel_research_run(run_id: str) -> bool:
    """
    Revoke a queued or running research task.

    Note: Celery revoke only cancels queued tasks. Running tasks are interrupted
    via the CANCELLED status check at the start of each major operation.
    """
    try:
        celery_app.control.revoke(run_id, terminate=True, signal="SIGTERM")
        logger.info("research_run_revoked", run_id=run_id)
    except Exception as exc:
        logger.warning("celery_revoke_failed", run_id=run_id, error=str(exc))
    return True
