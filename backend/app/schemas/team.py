"""Team and membership schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import MembershipStatus, TeamRole
from app.schemas.user import UserSummary


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Team name is too short.")
        return cleaned


class TeamResponse(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_team(cls, team: object) -> "TeamResponse":
        return cls(
            id=team.id,  # type: ignore[attr-defined]
            name=team.name,  # type: ignore[attr-defined]
            slug=team.slug,  # type: ignore[attr-defined]
            description=team.description,  # type: ignore[attr-defined]
            is_active=team.is_active,  # type: ignore[attr-defined]
            created_at=team.created_at,  # type: ignore[attr-defined]
            updated_at=team.updated_at,  # type: ignore[attr-defined]
        )


class TeamMemberCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    team_role: TeamRole = TeamRole.MEMBER
    status: MembershipStatus = MembershipStatus.ACTIVE


class TeamMemberUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    team_role: TeamRole | None = None
    status: MembershipStatus | None = None


class TeamMemberResponse(BaseModel):
    id: uuid.UUID
    team_id: uuid.UUID
    user: UserSummary
    team_role: str
    status: str
    joined_at: datetime
    updated_at: datetime

    @classmethod
    def from_membership(cls, membership: object) -> "TeamMemberResponse":
        return cls(
            id=membership.id,  # type: ignore[attr-defined]
            team_id=membership.team_id,  # type: ignore[attr-defined]
            user=UserSummary.from_user(membership.user),  # type: ignore[attr-defined]
            team_role=membership.team_role,  # type: ignore[attr-defined]
            status=membership.status,  # type: ignore[attr-defined]
            joined_at=membership.joined_at,  # type: ignore[attr-defined]
            updated_at=membership.updated_at,  # type: ignore[attr-defined]
        )


class PaginatedTeamMembers(BaseModel):
    items: list[TeamMemberResponse]
    total: int
