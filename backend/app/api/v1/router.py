"""Aggregate router for API v1.

New feature routers (nodes, agents, tasks, ...) will be included here.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import audit, auth, health, teams, users

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(teams.router)
api_router.include_router(audit.router)
