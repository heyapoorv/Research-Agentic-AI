import pytest
from unittest.mock import MagicMock, patch

from app.workers.research_tasks import (
    enqueue_research_run,
    cancel_research_run,
    _exponential_backoff,
)


def test_exponential_backoff():
    assert _exponential_backoff(0, base=30) == 30
    assert _exponential_backoff(1, base=30) == 60
    assert _exponential_backoff(2, base=30) == 120
    assert _exponential_backoff(10, base=30, max_delay=300) == 300


@patch("app.workers.research_tasks.execute_research_run.apply_async")
def test_enqueue_research_run(mock_apply_async):
    mock_result = MagicMock()
    mock_result.id = "test_run_123"
    mock_apply_async.return_value = mock_result

    task_id = enqueue_research_run("test_run_123")

    assert task_id == "test_run_123"
    mock_apply_async.assert_called_once_with(
        args=["test_run_123"],
        task_id="test_run_123",
        countdown=0,
    )


@patch("app.workers.research_tasks.celery_app.control.revoke")
def test_cancel_research_run(mock_revoke):
    result = cancel_research_run("test_run_123")

    assert result is True
    mock_revoke.assert_called_once_with("test_run_123", terminate=True, signal="SIGTERM")
