"""Team management endpoints (Team Manager foundation)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthContext,
    get_request_context,
    require_csrf,
    require_permission,
)
from app.core.context import RequestContext
from app.core.permissions import Permission
from app.db.session import get_session
from app.schemas.team import (
    PaginatedTeamMembers,
    TeamCreate,
    TeamMemberCreate,
    TeamMemberResponse,
    TeamMemberUpdate,
    TeamResponse,
)
from app.services import team_service

router = APIRouter(prefix="/teams", tags=["teams"])


@router.get("", response_model=list[TeamResponse])
async def list_teams(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthContext = Depends(require_permission(Permission.TEAMS_VIEW)),
    db: AsyncSession = Depends(get_session),
) -> list[TeamResponse]:
    teams = await team_service.list_teams(db, limit=limit, offset=offset)
    return [TeamResponse.from_team(team) for team in teams]


@router.post(
    "",
    response_model=TeamResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_team(
    payload: TeamCreate,
    ctx: AuthContext = Depends(require_permission(Permission.TEAMS_MANAGE)),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> TeamResponse:
    team = await team_service.create_team(
        db, data=payload, actor=ctx.user, context=context
    )
    return TeamResponse.from_team(team)


@router.get(
    "/{team_id}/members",
    response_model=PaginatedTeamMembers,
)
async def list_team_members(
    team_id: uuid.UUID,
    include_inactive: bool = Query(default=False),
    _: AuthContext = Depends(
        require_permission(Permission.TEAM_MEMBERS_VIEW)
    ),
    db: AsyncSession = Depends(get_session),
) -> PaginatedTeamMembers:
    await team_service.get_team(db, team_id)
    members, total = await team_service.list_members(
        db, team_id=team_id, include_inactive=include_inactive
    )
    return PaginatedTeamMembers(
        items=[TeamMemberResponse.from_membership(m) for m in members],
        total=total,
    )


@router.post(
    "/{team_id}/members",
    response_model=TeamMemberResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def add_team_member(
    team_id: uuid.UUID,
    payload: TeamMemberCreate,
    ctx: AuthContext = Depends(
        require_permission(Permission.TEAM_MEMBERS_MANAGE)
    ),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> TeamMemberResponse:
    team = await team_service.get_team(db, team_id)
    membership = await team_service.add_member(
        db, team=team, data=payload, actor=ctx.user, context=context
    )
    return TeamMemberResponse.from_membership(membership)


@router.patch(
    "/{team_id}/members/{membership_id}",
    response_model=TeamMemberResponse,
    dependencies=[Depends(require_csrf)],
)
async def update_team_member(
    team_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: TeamMemberUpdate,
    ctx: AuthContext = Depends(
        require_permission(Permission.TEAM_MEMBERS_MANAGE)
    ),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> TeamMemberResponse:
    await team_service.get_team(db, team_id)
    membership = await team_service.get_membership(
        db, team_id=team_id, membership_id=membership_id
    )
    membership = await team_service.update_member(
        db,
        membership=membership,
        data=payload,
        actor=ctx.user,
        context=context,
    )
    return TeamMemberResponse.from_membership(membership)


@router.post(
    "/{team_id}/members/{membership_id}/deactivate",
    response_model=TeamMemberResponse,
    dependencies=[Depends(require_csrf)],
)
async def deactivate_team_member(
    team_id: uuid.UUID,
    membership_id: uuid.UUID,
    ctx: AuthContext = Depends(
        require_permission(Permission.TEAM_MEMBERS_MANAGE)
    ),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> TeamMemberResponse:
    await team_service.get_team(db, team_id)
    membership = await team_service.get_membership(
        db, team_id=team_id, membership_id=membership_id
    )
    membership = await team_service.deactivate_member(
        db, membership=membership, actor=ctx.user, context=context
    )
    return TeamMemberResponse.from_membership(membership)
