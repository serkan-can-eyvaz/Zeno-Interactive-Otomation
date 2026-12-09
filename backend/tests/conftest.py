"""Test configuration.

Tests run against a dedicated PostgreSQL database derived from ``DATABASE_URL``
(``<name>_test``). The database is created automatically, the schema is built
from the SQLAlchemy metadata, and every test starts from a clean slate.
"""

from __future__ import annotations

import asyncio
import os
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.engine import make_url


def _test_database_url() -> str:
    override = os.environ.get("ZENO_TEST_DATABASE_URL")
    if override:
        return override

    current = os.environ.get(
        "DATABASE_URL",
        "postgresql+asyncpg://zeno:change-me-strong-password@localhost:5433/"
        "zeno_control_center",
    )
    parts = urlsplit(current)
    database = parts.path.lstrip("/") or "zeno_control_center"
    if not database.endswith("_test"):
        database = f"{database}_test"
    return urlunsplit(
        (parts.scheme, parts.netloc, f"/{database}", parts.query, parts.fragment)
    )


TEST_DATABASE_URL = _test_database_url()
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "test"
os.environ["DEBUG"] = "false"

# Imports must happen after the environment is configured.
from tests.helpers import OWNER_PASSWORD, login  # noqa: E402

import app.models  # noqa: E402,F401  - register metadata

from app.core.enums import RoleName  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.seed import seed_roles  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.role import Role  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services import auth_service  # noqa: E402
from app.services.bootstrap_service import create_first_owner  # noqa: E402


async def _ensure_database() -> None:
    url = make_url(TEST_DATABASE_URL)
    database = url.database
    assert database

    admin_url = url.set(database="postgres", drivername="postgresql")
    connection = await asyncpg.connect(
        admin_url.render_as_string(hide_password=False)
    )
    try:
        exists = await connection.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", database
        )
        if not exists:
            await connection.execute(f'CREATE DATABASE "{database}"')
    finally:
        await connection.close()


async def _reset_schema() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)


@pytest.fixture(scope="session", autouse=True)
def database_schema() -> None:
    asyncio.run(_ensure_database())
    asyncio.run(_reset_schema())


async def _clean_and_seed() -> None:
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE TABLE team_memberships, user_sessions, audit_logs, "
                "users, teams, roles RESTART IDENTITY CASCADE"
            )
        )
    async with SessionLocal() as session:
        await seed_roles(session)
        await session.commit()


@pytest.fixture(autouse=True)
def clean_state(database_schema: None) -> None:
    """Reset data before every test (sync fixture works for async tests too)."""
    asyncio.run(_clean_and_seed())
    auth_service.login_rate_limiter.reset_all()
    yield


@pytest_asyncio.fixture
async def db():
    async with SessionLocal() as session:
        yield session


@pytest_asyncio.fixture
async def client_factory():
    created: list[AsyncClient] = []

    def factory() -> AsyncClient:
        transport = ASGITransport(app=app)
        new_client = AsyncClient(transport=transport, base_url="http://test")
        created.append(new_client)
        return new_client

    yield factory

    for new_client in created:
        await new_client.aclose()


@pytest_asyncio.fixture
async def client(client_factory):
    return client_factory()


@pytest_asyncio.fixture
async def owner(db):
    return await create_first_owner(
        db,
        username="owner",
        email="owner@example.com",
        password=OWNER_PASSWORD,
        first_name="Zeno",
        last_name="Owner",
    )


@pytest_asyncio.fixture
async def owner_client(client, owner):
    response = await login(client, "owner", OWNER_PASSWORD)
    assert response.status_code == 200, response.text
    return client


@pytest_asyncio.fixture
async def user_factory(db):
    async def make(
        *,
        username: str = "member",
        email: str | None = None,
        password: str = "Member-Passw0rd!2026",
        role: RoleName = RoleName.MEMBER,
        is_active: bool = True,
    ) -> User:
        role_row = await db.scalar(
            select(Role).where(Role.name == role.value)
        )
        assert role_row is not None
        user = User(
            first_name="Test",
            last_name="User",
            username=username,
            email=email or f"{username}@example.com",
            password_hash=hash_password(password),
            role=role_row,
            role_id=role_row.id,
            is_active=is_active,
        )
        db.add(user)
        await db.commit()
        return user

    return make


