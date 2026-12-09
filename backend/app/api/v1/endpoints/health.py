"""Health check endpoints.

``liveness_router`` is mounted at the application root (``/health``).
``router`` is mounted under the versioned prefix (``/api/v1/health``).
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field

from app.core.config import settings
from app.db.session import check_database

liveness_router = APIRouter()
router = APIRouter()


class DatabaseHealth(BaseModel):
    status: str = Field(description="'ok' or 'error'")
    latency_ms: float | None = None
    error: str | None = None


class DetailedHealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    timestamp: datetime
    checks: dict[str, DatabaseHealth]


@liveness_router.get(
    "/health",
    summary="Liveness probe",
    description="Lightweight check that the application process is running.",
)
async def liveness() -> dict[str, str]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }


@router.get(
    "/health",
    response_model=DetailedHealthResponse,
    summary="Readiness probe",
    description="Checks the application and its database connection.",
)
async def readiness(response: Response) -> DetailedHealthResponse:
    database = await check_database()
    healthy = database["status"] == "ok"

    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return DetailedHealthResponse(
        status="ok" if healthy else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(timezone.utc),
        checks={"database": DatabaseHealth(**database)},
    )
