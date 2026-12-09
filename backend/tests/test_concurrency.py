"""Concurrency tests against real PostgreSQL.

These exercise the advisory-lock protected owner-governance paths with
separate database sessions running concurrently. They must not be emulated
with SQLite; the lock semantics are PostgreSQL-specific.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import func, select, text

from app.core.context import RequestContext
from app.core.enums import RoleName
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.db.locking import OWNER_GOVERNANCE_LOCK_KEY
from app.db.session import SessionLocal
from app.models.audit import AuditLog
from app.models.role import Role
from app.models.user import User
from app.schemas.user import UserUpdate
from app.services import user_service
from app.services.bootstrap_service import BootstrapError, create_first_owner
from tests.helpers import OWNER_PASSWORD

CTX = RequestContext(
    request_id="concurrency-test", ip_address="127.0.0.1", user_agent="pytest"
)


class AdvisoryLockCoordinator:
    """Deterministically prove a real PostgreSQL lock wait.

    The first caller that acquires the real transaction advisory lock pauses
    before doing any work. A separate PostgreSQL connection polls
    ``pg_locks``/``pg_stat_activity`` until it observes the second caller
    blocked on that exact advisory lock (``granted = false`` and
    ``wait_event = 'advisory'``). Only then is the holder released. The
    production lock implementation is used unchanged.
    """

    def __init__(self, real_lock) -> None:
        self._real_lock = real_lock
        self._holder_paused = False
        self.release_holder = asyncio.Event()

    async def lock(self, db) -> None:
        await self._real_lock(db)
        if not self._holder_paused:
            self._holder_paused = True
            await asyncio.wait_for(self.release_holder.wait(), timeout=15)


classid = (OWNER_GOVERNANCE_LOCK_KEY >> 32) & 0xFFFFFFFF
objid = OWNER_GOVERNANCE_LOCK_KEY & 0xFFFFFFFF

_WAITING_LOCK_QUERY = text(
    """
    SELECT count(*)
    FROM pg_locks l
    JOIN pg_stat_activity a ON a.pid = l.pid
    WHERE l.locktype = 'advisory'
      AND l.granted = false
      AND l.classid = CAST(:classid AS oid)
      AND l.objid = CAST(:objid AS oid)
      AND l.objsubid = 1
      AND a.wait_event_type = 'Lock'
      AND a.wait_event = 'advisory'
    """
)


async def _wait_for_postgres_lock_waiter(timeout: float = 10.0) -> int:
    """Poll a separate connection until PostgreSQL reports the waiter."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    async with SessionLocal() as monitor:
        while loop.time() < deadline:
            count = (
                await monitor.scalar(
                    _WAITING_LOCK_QUERY,
                    {"classid": classid, "objid": objid},
                )
                or 0
            )
            if count > 0:
                return count
            await asyncio.sleep(0.05)
    raise AssertionError(
        "PostgreSQL never reported a waiter on the owner advisory lock"
    )


async def _run_with_real_lock_contention(coordinator, coroutines):
    """Start both operations, prove the DB wait, then release the holder."""
    tasks = [asyncio.create_task(coroutine) for coroutine in coroutines]
    try:
        waiter_count = await _wait_for_postgres_lock_waiter()
        assert waiter_count >= 1
    except Exception:
        coordinator.release_holder.set()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
    coordinator.release_holder.set()
    return await asyncio.gather(*tasks)


@pytest.fixture
def coordinated_owner_lock(monkeypatch):
    from app.db import locking

    coordinator = AdvisoryLockCoordinator(
        locking.acquire_owner_governance_lock
    )
    monkeypatch.setattr(
        "app.services.user_service.acquire_owner_governance_lock",
        coordinator.lock,
    )
    monkeypatch.setattr(
        "app.services.bootstrap_service.acquire_owner_governance_lock",
        coordinator.lock,
    )
    return coordinator


async def _bootstrap(username: str, email: str) -> tuple[str, str]:
    async with SessionLocal() as session:
        try:
            await create_first_owner(
                session,
                username=username,
                email=email,
                password=OWNER_PASSWORD,
                first_name="Owner",
                last_name=username,
            )
            return ("ok", username)
        except BootstrapError:
            return ("error", username)


async def _create_two_owners() -> tuple[uuid.UUID, uuid.UUID]:
    """Insert two active owners directly (no bootstrap path in this helper)."""
    async with SessionLocal() as session:
        role = await session.scalar(
            select(Role).where(Role.name == RoleName.OWNER.value)
        )
        assert role is not None
        first = User(
            first_name="Owner",
            last_name="One",
            username="owner1",
            email="owner1@example.com",
            password_hash=hash_password(OWNER_PASSWORD),
            role=role,
            role_id=role.id,
            is_active=True,
        )
        second = User(
            first_name="Owner",
            last_name="Two",
            username="owner2",
            email="owner2@example.com",
            password_hash=hash_password(OWNER_PASSWORD),
            role=role,
            role_id=role.id,
            is_active=True,
        )
        session.add_all([first, second])
        await session.commit()
        return first.id, second.id


async def _demote(actor_id: uuid.UUID, target_id: uuid.UUID) -> str:
    async with SessionLocal() as session:
        actor = await user_service.get_user(session, actor_id)
        target = await user_service.get_user(session, target_id)
        try:
            await user_service.update_user(
                session,
                target=target,
                data=UserUpdate(role=RoleName.MEMBER),
                actor=actor,
                context=CTX,
            )
            return "ok"
        except AppError as exc:
            return exc.code


async def _deactivate(actor_id: uuid.UUID, target_id: uuid.UUID) -> str:
    async with SessionLocal() as session:
        actor = await user_service.get_user(session, actor_id)
        target = await user_service.get_user(session, target_id)
        try:
            await user_service.set_active(
                session,
                target=target,
                active=False,
                actor=actor,
                context=CTX,
            )
            return "ok"
        except AppError as exc:
            return exc.code


async def _active_owner_count() -> int:
    async with SessionLocal() as session:
        return (
            await session.scalar(
                select(func.count(User.id))
                .join(Role, User.role_id == Role.id)
                .where(
                    Role.name == RoleName.OWNER.value,
                    User.is_active.is_(True),
                )
            )
            or 0
        )


@pytest.mark.asyncio
async def test_concurrent_bootstrap_only_one_succeeds(
    coordinated_owner_lock,
) -> None:
    results = await _run_with_real_lock_contention(
        coordinated_owner_lock,
        [
            _bootstrap("boot-a", "boot-a@example.com"),
            _bootstrap("boot-b", "boot-b@example.com"),
        ],
    )

    outcomes = sorted(result[0] for result in results)
    assert outcomes == ["error", "ok"]

    winner = next(username for status, username in results if status == "ok")
    loser = next(username for status, username in results if status == "error")

    async with SessionLocal() as session:
        users = list((await session.scalars(select(User))).all())
        assert len(users) == 1
        assert users[0].username == winner

        # The failed attempt left no partial user or duplicate audit entry.
        loser_row = await session.scalar(
            select(User).where(User.username == loser)
        )
        assert loser_row is None
        bootstrap_events = (
            await session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.event_type == "bootstrap_owner_created"
                )
            )
            or 0
        )
        assert bootstrap_events == 1


@pytest.mark.asyncio
async def test_concurrent_owner_demotions_keep_one_active_owner(
    coordinated_owner_lock,
) -> None:
    owner1, owner2 = await _create_two_owners()

    # Owner 1 demotes owner 2 while owner 2 demotes owner 1.
    results = await _run_with_real_lock_contention(
        coordinated_owner_lock,
        [
            _demote(owner1, owner2),
            _demote(owner2, owner1),
        ],
    )

    assert results.count("ok") == 1
    assert await _active_owner_count() >= 1


@pytest.mark.asyncio
async def test_concurrent_owner_deactivations_keep_one_active_owner(
    coordinated_owner_lock,
) -> None:
    owner1, owner2 = await _create_two_owners()

    # Owner 1 deactivates owner 2 while owner 2 deactivates owner 1.
    results = await _run_with_real_lock_contention(
        coordinated_owner_lock,
        [
            _deactivate(owner1, owner2),
            _deactivate(owner2, owner1),
        ],
    )

    assert results.count("ok") == 1
    assert await _active_owner_count() >= 1


@pytest.mark.asyncio
async def test_failed_bootstrap_rolls_back_cleanly() -> None:
    async with SessionLocal() as session:
        await create_first_owner(
            session,
            username="existing",
            email="existing@example.com",
            password=OWNER_PASSWORD,
            first_name="Existing",
            last_name="Owner",
        )

    async with SessionLocal() as session:
        with pytest.raises(BootstrapError):
            await create_first_owner(
                session,
                username="failed",
                email="failed@example.com",
                password=OWNER_PASSWORD,
                first_name="Failed",
                last_name="Owner",
            )

    async with SessionLocal() as session:
        count = await session.scalar(select(func.count(User.id)))
        assert count == 1
        failed = await session.scalar(
            select(User).where(User.username == "failed")
        )
        assert failed is None
