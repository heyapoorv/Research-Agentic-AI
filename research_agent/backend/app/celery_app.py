"""
Celery application factory.

Imports from here are used by both the FastAPI app (to enqueue tasks)
and the Celery worker process (to execute them).

Usage:
    from app.celery_app import celery_app
"""
from __future__ import annotations

from celery import Celery

from app.core.config import settings


def make_celery() -> Celery:
    celery = Celery(
        settings.app_name,
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["app.workers.research_tasks"],
    )

    celery.conf.update(
        # Broker Timeouts & Retries
        broker_connection_timeout=2.0,
        broker_connection_max_retries=1,
        # Serialization
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        # Timezone
        timezone="UTC",
        enable_utc=True,
        # Reliability
        task_acks_late=True,          # Ack only after successful completion
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1, # Fair distribution — important for long tasks
        # Retry defaults (tasks override per-task)
        task_max_retries=3,
        # Results
        result_expires=3600,          # 1 hour — results kept in Redis
        # Logging
        worker_hijack_root_logger=False,
        worker_redirect_stdouts=False,
        # Beat schedule (optional, for periodic tasks)
        beat_schedule={},
    )

    return celery


celery_app = make_celery()
