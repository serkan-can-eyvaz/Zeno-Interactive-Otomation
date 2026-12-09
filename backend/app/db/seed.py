"""Seed data shared by migrations and tests."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import RoleName
from app.models.role import Role

ROLE_DESCRIPTIONS: dict[RoleName, str] = {
    RoleName.OWNER: "Full control, including owner management.",
    RoleName.ADMIN: "Manages users, teams and audit access.",
    RoleName.MEMBER: "Can browse users and team structure.",
    RoleName.VIEWER: "Read-only access to team structure.",
}


async def seed_roles(session: AsyncSession) -> None:
    """Insert any missing system roles."""
    existing = set((await session.scalars(select(Role.name))).all())
    for role in RoleName:
        if role.value not in existing:
            session.add(Role(name=role.value, description=ROLE_DESCRIPTIONS[role]))
    await session.flush()
