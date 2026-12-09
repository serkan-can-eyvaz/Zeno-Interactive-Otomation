"""Async SQLAlchemy engine and session helpers."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import settings

logger = logging.getLogger(__name__)

# Tests use per-test event loops, so connections must not be reused across
# loops. A NullPool keeps each connection bound to the loop that created it.
_engine_options: dict[str, object] = {"pool_pre_ping": True, "echo": settings.debug}
if settings.app_env == "test":
    _engine_options["poolclass"] = NullPool

engine: AsyncEngine = create_async_engine(
    settings.database_url, **_engine_options
)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields a database session."""
    async with SessionLocal() as session:
        yield session


async def check_database() -> dict[str, object]:
    """Verify database connectivity.

    Returns a small status dictionary rather than raising, so health
    endpoints can report the failure in a structured way.
    """
    started = time.perf_counter()
    try:
        async with asyncio.timeout(settings.db_health_timeout_seconds):
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return {"status": "ok", "latency_ms": latency_ms}
    except Exception as exc:  # noqa: BLE001 - health check must not raise
        logger.warning("Database health check failed: %s", exc)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return {
            "status": "error",
            "latency_ms": latency_ms,
            "error": exc.__class__.__name__,
        }


async def dispose_engine() -> None:
    """Dispose of the connection pool on application shutdown."""
    await engine.dispose()
