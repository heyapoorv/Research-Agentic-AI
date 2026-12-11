"""
API test conftest — creates a test client backed by an in-memory SQLite database.

Pattern:
  1. Spin up SQLite in-memory engine.
  2. Override the app's DB dependency to use it.
  3. Create all tables via Base.metadata.create_all.
  4. Yield an httpx AsyncClient.
"""
import os
os.environ.setdefault("TOOL_EXECUTION_MODE", "local")

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401 — ensures all tables are registered on Base.metadata
from app.api.main import create_app
from app.core.database import Base, override_engine
from app.core.dependencies import (
    get_current_user_id,
    get_db,
    rate_limit_creation,
    require_current_user,
    require_current_user_id,
)
from app.models.enums import UserRole
from app.models.user import User

from app.celery_app import celery_app

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"
TEST_USER_ID = "test-user-00000000"


@pytest_asyncio.fixture(scope="function")
async def test_app():
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    """
    Creates a fresh FastAPI app instance with an in-memory SQLite DB
    for each test function, ensuring full isolation.
    """
    engine = create_async_engine(TEST_DB_URL, echo=False)
    # Register the SQLite engine globally so all lazy calls use it
    override_engine(engine)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    application = create_app()

    # Override DB dependency to use the test session
    async def override_get_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    # Override auth to always return the test user / ID
    async def override_auth():
        return TEST_USER_ID

    async def override_user():
        return User(
            id=TEST_USER_ID,
            email="test@example.com",
            hashed_password="x",
            full_name="Test User",
            role=UserRole.RESEARCHER,
            is_active=True,
        )

    async def override_rate_limit():
        return None

    application.dependency_overrides[get_db] = override_get_db
    application.dependency_overrides[get_current_user_id] = override_auth
    application.dependency_overrides[require_current_user_id] = override_auth
    application.dependency_overrides[require_current_user] = override_user
    application.dependency_overrides[rate_limit_creation] = override_rate_limit

    yield application

    await engine.dispose()
    # Reset the global engine so the next test gets a fresh one
    override_engine(None)


@pytest_asyncio.fixture(scope="function")
async def client(test_app):
    """Yields an async httpx client for the test app."""
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as ac:
        yield ac


@pytest_asyncio.fixture(scope="function")
async def db_session(test_app):
    """Yields an async DB session for repository unit tests."""
    from app.core.database import get_session_factory
    factory = get_session_factory()
    async with factory() as session:
        yield session
        await session.rollback()
