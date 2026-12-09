"""Aggregate router for API v1.

New feature routers (nodes, agents, tasks, ...) will be included here.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import health

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
