"""Authentication, session and CSRF tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core.config import settings
from app.models.user import UserSession
from tests.helpers import (
    NEW_PASSWORD,
    OWNER_PASSWORD,
    TEST_PASSWORD,
    csrf_headers,
    login,
)


@pytest.mark.asyncio
async def test_login_success_sets_secure_cookie_attributes(client, owner) -> None:
    response = await login(client, "owner", OWNER_PASSWORD)

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["username"] == "owner"
    assert body["user"]["role"] == "owner"
    assert body["csrf_token"]

    set_cookies = response.headers.get_list("set-cookie")
    session_cookie = next(
        cookie
        for cookie in set_cookies
        if cookie.startswith(settings.session_cookie_name)
    ).lower()
    assert "httponly" in session_cookie
    assert "samesite=lax" in session_cookie
    if settings.session_cookie_secure:
        assert "secure" in session_cookie

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert "users:create" in me.json()["permissions"]


@pytest.mark.asyncio
async def test_wrong_password_is_rejected_with_generic_error(client, owner) -> None:
    response = await login(client, "owner", "Wrong-Passw0rd!x")

    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "invalid_credentials"
    assert body["error"]["message"] == "Invalid username or password."


@pytest.mark.asyncio
async def test_unknown_user_is_rejected_with_same_error(client, owner) -> None:
    response = await login(client, "nobody", "Wrong-Passw0rd!x")

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Invalid username or password."


@pytest.mark.asyncio
async def test_inactive_user_cannot_login(client, user_factory) -> None:
    await user_factory(username="disabled", is_active=False)

    response = await login(client, "disabled", TEST_PASSWORD)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


@pytest.mark.asyncio
async def test_logout_invalidates_session(client, owner, db) -> None:
    assert (await login(client, "owner", OWNER_PASSWORD)).status_code == 200

    response = await client.post(
        "/api/v1/auth/logout", headers=csrf_headers(client)
    )
    assert response.status_code == 200
    assert (await client.get("/api/v1/auth/me")).status_code == 401

    sessions = (await db.scalars(select(UserSession))).all()
    assert len(sessions) == 1
    assert sessions[0].revoked_at is not None


@pytest.mark.asyncio
async def test_expired_session_is_rejected(client, owner, db) -> None:
    assert (await login(client, "owner", OWNER_PASSWORD)).status_code == 200

    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db.execute(update(UserSession).values(expires_at=past))
    await db.commit()

    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


@pytest.mark.asyncio
async def test_change_password_revokes_sessions_and_updates_login(
    client, owner
) -> None:
    assert (await login(client, "owner", OWNER_PASSWORD)).status_code == 200

    response = await client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": OWNER_PASSWORD,
            "new_password": NEW_PASSWORD,
        },
        headers=csrf_headers(client),
    )
    assert response.status_code == 200

    # Current session was revoked and cookies cleared.
    assert (await client.get("/api/v1/auth/me")).status_code == 401

    assert (await login(client, "owner", OWNER_PASSWORD)).status_code == 401
    assert (await login(client, "owner", NEW_PASSWORD)).status_code == 200


@pytest.mark.asyncio
async def test_password_change_requires_csrf(client, owner) -> None:
    assert (await login(client, "owner", OWNER_PASSWORD)).status_code == 200

    response = await client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": OWNER_PASSWORD,
            "new_password": NEW_PASSWORD,
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"

    wrong = await client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": OWNER_PASSWORD,
            "new_password": NEW_PASSWORD,
        },
        headers={"X-CSRF-Token": "not-the-cookie-value"},
    )
    assert wrong.status_code == 403


@pytest.mark.asyncio
async def test_login_rate_limit(client, owner) -> None:
    for _ in range(settings.auth_max_login_attempts):
        response = await login(client, "owner", "Wrong-Passw0rd!x")
        assert response.status_code == 401

    blocked = await login(client, "owner", OWNER_PASSWORD)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert blocked.json()["error"]["details"]["retry_after_seconds"] >= 1


@pytest.mark.asyncio
async def test_anonymous_cannot_access_protected_endpoints(client) -> None:
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"

    response = await client.get("/api/v1/users")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_session_management_lists_and_revokes_own_sessions(
    client_factory, owner
) -> None:
    first = client_factory()
    second = client_factory()
    assert (await login(first, "owner", OWNER_PASSWORD)).status_code == 200
    assert (await login(second, "owner", OWNER_PASSWORD)).status_code == 200

    listed = await first.get("/api/v1/auth/sessions")
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 2
    current = next(item for item in items if item["is_current"])
    other = next(item for item in items if not item["is_current"])

    revoked = await first.delete(
        f"/api/v1/auth/sessions/{other['id']}",
        headers=csrf_headers(first),
    )
    assert revoked.status_code == 200
    assert (await second.get("/api/v1/auth/me")).status_code == 401
    assert (await first.get("/api/v1/auth/me")).status_code == 200
    assert current["id"]
