"""
Shared SQLAlchemy base and database session management.
Engine creation is LAZY — the engine is built on first use, not at import time.
This allows tests to set the DATABASE_URL env var before any engine is created.
"""
import uuid
from datetime import datetime
from typing import AsyncGenerator

from sqlalchemy import DateTime, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


# ---------------------------------------------------------------------------
# Declarative Base with shared audit columns
# ---------------------------------------------------------------------------
class Base(DeclarativeBase):
    pass


class TimestampMixin:
    """Adds created_at / updated_at to every model."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


def new_uuid() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Lazy engine + session factory
# ---------------------------------------------------------------------------
_engine = None
_AsyncSessionLocal = None


def get_engine():
    """Return (or create) the singleton async engine."""
    global _engine
    if _engine is None:
        from app.core.config import settings  # deferred import avoids circular deps

        _engine = create_async_engine(
            settings.database_url,
            echo=settings.environment == "development",
            pool_pre_ping=True,
        )
    return _engine


def get_session_factory():
    """Return (or create) the singleton async session factory."""
    global _AsyncSessionLocal
    if _AsyncSessionLocal is None:
        _AsyncSessionLocal = async_sessionmaker(
            get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _AsyncSessionLocal


def override_engine(engine) -> None:
    """
    Replace the global engine + session factory.
    Called by tests to inject a SQLite in-memory engine before any session is used.
    """
    global _engine, _AsyncSessionLocal
    _engine = engine
    _AsyncSessionLocal = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency – yields an async DB session."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

