"""Bootstrap owner creation tests."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models.user import User
from app.services.bootstrap_service import BootstrapError, create_first_owner
from tests.helpers import OWNER_PASSWORD


@pytest.mark.asyncio
async def test_first_owner_is_created(db) -> None:
    user = await create_first_owner(
        db,
        username="founder",
        email="founder@example.com",
        password=OWNER_PASSWORD,
        first_name="Zeno",
        last_name="Founder",
    )

    assert user.username == "founder"
    assert user.role.name == "owner"
    assert user.is_active is True
    assert user.password_hash.startswith("$argon2id$")
    assert user.password_hash != OWNER_PASSWORD


@pytest.mark.asyncio
async def test_second_bootstrap_run_is_refused(db) -> None:
    await create_first_owner(
        db,
        username="founder",
        email="founder@example.com",
        password=OWNER_PASSWORD,
        first_name="Zeno",
        last_name="Founder",
    )

    with pytest.raises(BootstrapError):
        await create_first_owner(
            db,
            username="intruder",
            email="intruder@example.com",
            password=OWNER_PASSWORD,
            first_name="Bad",
            last_name="Actor",
        )

    count = await db.scalar(select(func.count(User.id)))
    assert count == 1
    intruder = await db.scalar(
        select(User).where(User.username == "intruder")
    )
    assert intruder is None


@pytest.mark.asyncio
async def test_bootstrap_rejects_weak_password(db) -> None:
    with pytest.raises(BootstrapError):
        await create_first_owner(
            db,
            username="founder",
            email="founder@example.com",
            password="weak",
            first_name="Zeno",
            last_name="Founder",
        )

    count = await db.scalar(select(func.count(User.id)))
    assert count == 0
