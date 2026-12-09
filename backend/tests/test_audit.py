"""Audit log coverage and secret-handling tests."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.enums import AuditEventType, AuditResult
from app.models.audit import AuditLog
from tests.helpers import (
    NEW_PASSWORD,
    OWNER_PASSWORD,
    TEST_PASSWORD,
    csrf_headers,
    login,
)


async def _entries(db) -> list[AuditLog]:
    return list(
        (await db.scalars(select(AuditLog).order_by(AuditLog.created_at))).all()
    )


@pytest.mark.asyncio
async def test_login_success_and_logout_are_audited(client, owner, db) -> None:
    assert (await login(client, "owner", OWNER_PASSWORD)).status_code == 200

    entries = await _entries(db)
    success = next(
        entry
        for entry in entries
        if entry.event_type == AuditEventType.LOGIN_SUCCESS.value
    )
    assert success.result == AuditResult.SUCCESS.value
    assert success.actor_user_id == owner.id
    assert success.request_id

    assert (
        await client.post(
            "/api/v1/auth/logout", headers=csrf_headers(client)
        )
    ).status_code == 200
    await db.commit()  # end the read transaction and see the new commit

    entries = await _entries(db)
    assert any(
        entry.event_type == AuditEventType.LOGOUT.value for entry in entries
    )


@pytest.mark.asyncio
async def test_failed_login_is_audited(client, owner, db) -> None:
    assert (await login(client, "owner", "Wrong-Passw0rd!x")).status_code == 401

    failure = next(
        entry
        for entry in await _entries(db)
        if entry.event_type == AuditEventType.LOGIN_FAILURE.value
    )
    assert failure.result == AuditResult.FAILURE.value
    assert failure.actor_user_id is None
    assert failure.detail == {"reason": "invalid_credentials"}


@pytest.mark.asyncio
async def test_audit_records_never_contain_secrets(client, owner, db) -> None:
    assert (await login(client, "owner", OWNER_PASSWORD)).status_code == 200
    raw_session_token = client.cookies.get(settings.session_cookie_name)
    assert raw_session_token

    response = await client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": OWNER_PASSWORD,
            "new_password": NEW_PASSWORD,
        },
        headers=csrf_headers(client),
    )
    assert response.status_code == 200

    serialized = " ".join(
        str(
            (
                entry.event_type,
                entry.resource_type,
                entry.resource_id,
                entry.request_id,
                entry.detail,
            )
        )
        for entry in await _entries(db)
    )

    assert OWNER_PASSWORD not in serialized
    assert NEW_PASSWORD not in serialized
    assert raw_session_token not in serialized


@pytest.mark.asyncio
async def test_audit_endpoint_requires_permission(
    client, owner, user_factory, client_factory
) -> None:
    assert (await login(client, "owner", OWNER_PASSWORD)).status_code == 200
    owner_view = await client.get("/api/v1/audit-logs")
    assert owner_view.status_code == 200
    assert owner_view.json()["total"] >= 1

    await user_factory(username="member")
    member_client = client_factory()
    assert (
        await login(member_client, "member", TEST_PASSWORD)
    ).status_code == 200
    assert (await member_client.get("/api/v1/audit-logs")).status_code == 403


@pytest.mark.asyncio
async def test_audit_event_filter(client, owner) -> None:
    assert (await login(client, "owner", OWNER_PASSWORD)).status_code == 200

    response = await client.get("/api/v1/audit-logs?event_type=login_success")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 1
    assert all(
        item["event_type"] == "login_success" for item in body["items"]
    )
