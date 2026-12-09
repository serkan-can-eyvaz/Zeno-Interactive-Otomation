"""Team and membership management."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.context import RequestContext
from app.core.enums import (
    AuditEventType,
    AuditResult,
    MembershipStatus,
)
from app.core.exceptions import AppError
from app.models.team import Team, TeamMembership
from app.models.user import User
from app.schemas.team import TeamCreate, TeamMemberCreate, TeamMemberUpdate
from app.services import audit_service


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "team"


async def get_team(db: AsyncSession, team_id: uuid.UUID) -> Team:
    team = await db.scalar(select(Team).where(Team.id == team_id))
    if team is None:
        raise AppError("Team not found.", code="not_found", status_code=404)
    return team


async def list_teams(
    db: AsyncSession, *, limit: int = 100, offset: int = 0
) -> list[Team]:
    teams = await db.scalars(
        select(Team).order_by(Team.name).limit(limit).offset(offset)
    )
    return list(teams)


async def create_team(
    db: AsyncSession,
    *,
    data: TeamCreate,
    actor: User,
    context: RequestContext,
) -> Team:
    team = Team(
        name=data.name,
        slug=_slugify(data.name),
        description=data.description,
    )
    db.add(team)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise AppError(
            "A team with this name already exists.",
            code="conflict",
            status_code=409,
        )

    await audit_service.record(
        db,
        event_type=AuditEventType.TEAM_CREATED,
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=actor.id,
        resource_type="team",
        resource_id=str(team.id),
        detail={"name": team.name},
    )
    await db.commit()
    return team


async def get_membership(
    db: AsyncSession,
    *,
    team_id: uuid.UUID,
    membership_id: uuid.UUID,
) -> TeamMembership:
    membership = await db.scalar(
        select(TeamMembership).where(
            TeamMembership.id == membership_id,
            TeamMembership.team_id == team_id,
        )
    )
    if membership is None:
        raise AppError(
            "Team membership not found.", code="not_found", status_code=404
        )
    return membership


async def list_members(
    db: AsyncSession,
    *,
    team_id: uuid.UUID,
    include_inactive: bool = False,
) -> tuple[list[TeamMembership], int]:
    filters = [TeamMembership.team_id == team_id]
    if not include_inactive:
        filters.append(TeamMembership.status == MembershipStatus.ACTIVE.value)

    total = (
        await db.scalar(select(func.count(TeamMembership.id)).where(*filters))
        or 0
    )
    members = await db.scalars(
        select(TeamMembership)
        .where(*filters)
        .order_by(TeamMembership.joined_at)
    )
    return list(members), total


async def add_member(
    db: AsyncSession,
    *,
    team: Team,
    data: TeamMemberCreate,
    actor: User,
    context: RequestContext,
) -> TeamMembership:
    user = await db.scalar(
        select(User)
        .options(selectinload(User.role))
        .where(User.id == data.user_id)
    )
    if user is None:
        raise AppError("User not found.", code="not_found", status_code=404)

    membership = TeamMembership(
        team=team,
        team_id=team.id,
        user=user,
        user_id=user.id,
        team_role=data.team_role.value,
        status=data.status.value,
    )
    db.add(membership)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise AppError(
            "This user is already a member of the team.",
            code="conflict",
            status_code=409,
        )

    await audit_service.record(
        db,
        event_type=AuditEventType.TEAM_MEMBERSHIP_CHANGED,
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=actor.id,
        resource_type="team_membership",
        resource_id=str(membership.id),
        detail={
            "action": "added",
            "team_id": str(team.id),
            "user_id": str(user.id),
            "team_role": membership.team_role,
            "status": membership.status,
        },
    )
    await db.commit()
    return membership


async def update_member(
    db: AsyncSession,
    *,
    membership: TeamMembership,
    data: TeamMemberUpdate,
    actor: User,
    context: RequestContext,
) -> TeamMembership:
    changes: dict[str, str] = {}
    if data.team_role is not None and data.team_role.value != membership.team_role:
        membership.team_role = data.team_role.value
        changes["team_role"] = data.team_role.value
    if data.status is not None and data.status.value != membership.status:
        membership.status = data.status.value
        changes["status"] = data.status.value

    if changes:
        await audit_service.record(
            db,
            event_type=AuditEventType.TEAM_MEMBERSHIP_CHANGED,
            result=AuditResult.SUCCESS,
            context=context,
            actor_user_id=actor.id,
            resource_type="team_membership",
            resource_id=str(membership.id),
            detail={
                "action": "updated",
                "team_id": str(membership.team_id),
                "user_id": str(membership.user_id),
                **changes,
            },
        )
        await db.commit()

    return membership


async def deactivate_member(
    db: AsyncSession,
    *,
    membership: TeamMembership,
    actor: User,
    context: RequestContext,
) -> TeamMembership:
    """Soft-remove a member while keeping the membership record intact."""
    if membership.status != MembershipStatus.INACTIVE.value:
        membership.status = MembershipStatus.INACTIVE.value
        await audit_service.record(
            db,
            event_type=AuditEventType.TEAM_MEMBERSHIP_CHANGED,
            result=AuditResult.SUCCESS,
            context=context,
            actor_user_id=actor.id,
            resource_type="team_membership",
            resource_id=str(membership.id),
            detail={
                "action": "deactivated",
                "team_id": str(membership.team_id),
                "user_id": str(membership.user_id),
            },
        )
        await db.commit()

    return membership
