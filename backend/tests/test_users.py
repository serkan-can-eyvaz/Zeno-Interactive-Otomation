"""User management and RBAC tests."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.core.enums import RoleName
from app.core.exceptions import AppError
from app.models.user import User
from app.services import user_service
from tests.helpers import (
    TEST_PASSWORD,
    csrf_headers,
    login,
)


def _new_user_payload(**overrides) -> dict[str, str]:
    payload = {
        "first_name": "New",
        "last_name": "Member",
        "username": "newmember",
        "email": "newmember@example.com",
        "password": TEST_PASSWORD,
        "role": "member",
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_owner_can_create_user_and_password_is_hashed(
    owner_client, db
) -> None:
    response = await owner_client.post(
        "/api/v1/users",
        json=_new_user_payload(),
        headers=csrf_headers(owner_client),
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["username"] == "newmember"
    assert body["role"] == "member"
    assert "password" not in body
    assert "password_hash" not in body

    user = await db.scalar(
        select(User).where(User.username == "newmember")
    )
    assert user is not None
    assert user.password_hash != TEST_PASSWORD
    assert user.password_hash.startswith("$argon2id$")


@pytest.mark.asyncio
async def test_duplicate_email_and_username_are_rejected(owner_client) -> None:
    headers = csrf_headers(owner_client)
    first = await owner_client.post(
        "/api/v1/users", json=_new_user_payload(), headers=headers
    )
    assert first.status_code == 201

    duplicate_email = await owner_client.post(
        "/api/v1/users",
        json=_new_user_payload(username="othername"),
        headers=headers,
    )
    assert duplicate_email.status_code == 409
    assert duplicate_email.json()["error"]["code"] == "conflict"

    duplicate_username = await owner_client.post(
        "/api/v1/users",
        json=_new_user_payload(email="other@example.com"),
        headers=headers,
    )
    assert duplicate_username.status_code == 409


@pytest.mark.asyncio
async def test_weak_password_is_rejected(owner_client) -> None:
    response = await owner_client.post(
        "/api/v1/users",
        json=_new_user_payload(password="weak"),
        headers=csrf_headers(owner_client),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.asyncio
async def test_inactive_user_cannot_login(
    owner_client, user_factory, client_factory
) -> None:
    member = await user_factory(username="inactive")
    response = await owner_client.post(
        f"/api/v1/users/{member.id}/deactivate",
        headers=csrf_headers(owner_client),
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    member_client = client_factory()
    login_response = await login(member_client, "inactive", TEST_PASSWORD)
    assert login_response.status_code == 401


@pytest.mark.asyncio
async def test_member_permissions(owner_client, user_factory, client_factory) -> None:
    member = await user_factory(username="member")
    member_client = client_factory()
    assert (
        await login(member_client, "member", TEST_PASSWORD)
    ).status_code == 200

    # Members can browse the directory but cannot manage users.
    assert (await member_client.get("/api/v1/users")).status_code == 200
    forbidden = await member_client.post(
        "/api/v1/users",
        json=_new_user_payload(username="sneaky", email="sneaky@example.com"),
        headers=csrf_headers(member_client),
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"

    # Self-service profile update is allowed.
    own_update = await member_client.patch(
        f"/api/v1/users/{member.id}",
        json={"first_name": "Updated"},
        headers=csrf_headers(member_client),
    )
    assert own_update.status_code == 200
    assert own_update.json()["first_name"] == "Updated"

    # Changing another user's profile is not.
    other = await user_factory(
        username="other", email="other@example.com"
    )
    other_update = await member_client.patch(
        f"/api/v1/users/{other.id}",
        json={"first_name": "Hacked"},
        headers=csrf_headers(member_client),
    )
    assert other_update.status_code == 403


@pytest.mark.asyncio
async def test_member_cannot_escalate_own_role(client_factory, user_factory) -> None:
    member = await user_factory(username="member")
    member_client = client_factory()
    assert (
        await login(member_client, "member", TEST_PASSWORD)
    ).status_code == 200

    response = await member_client.patch(
        f"/api/v1/users/{member.id}",
        json={"role": "admin"},
        headers=csrf_headers(member_client),
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "cannot_change_own_role"


@pytest.mark.asyncio
async def test_viewer_cannot_list_users_but_can_view_self(
    client_factory, user_factory
) -> None:
    viewer = await user_factory(username="viewer", role=RoleName.VIEWER)
    viewer_client = client_factory()
    assert (
        await login(viewer_client, "viewer", TEST_PASSWORD)
    ).status_code == 200

    assert (await viewer_client.get("/api/v1/users")).status_code == 403
    assert (
        await viewer_client.get(f"/api/v1/users/{viewer.id}")
    ).status_code == 200


@pytest.mark.asyncio
async def test_admin_can_create_and_deactivate_members(
    client_factory, user_factory
) -> None:
    await user_factory(username="admin", role=RoleName.ADMIN)
    admin_client = client_factory()
    assert (
        await login(admin_client, "admin", TEST_PASSWORD)
    ).status_code == 200

    created = await admin_client.post(
        "/api/v1/users",
        json=_new_user_payload(username="managed", email="managed@example.com"),
        headers=csrf_headers(admin_client),
    )
    assert created.status_code == 201
    created_id = created.json()["id"]

    deactivated = await admin_client.post(
        f"/api/v1/users/{created_id}/deactivate",
        headers=csrf_headers(admin_client),
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False


@pytest.mark.asyncio
async def test_admin_cannot_touch_owner_or_grant_owner(
    client_factory, user_factory, owner
) -> None:
    await user_factory(username="admin", role=RoleName.ADMIN)
    admin_client = client_factory()
    assert (
        await login(admin_client, "admin", TEST_PASSWORD)
    ).status_code == 200
    headers = csrf_headers(admin_client)

    deactivate_owner = await admin_client.post(
        f"/api/v1/users/{owner.id}/deactivate", headers=headers
    )
    assert deactivate_owner.status_code == 403

    patch_owner = await admin_client.patch(
        f"/api/v1/users/{owner.id}",
        json={"first_name": "Nope"},
        headers=headers,
    )
    assert patch_owner.status_code == 403

    create_owner = await admin_client.post(
        "/api/v1/users",
        json=_new_user_payload(
            username="owner2",
            email="owner2@example.com",
            role="owner",
        ),
        headers=headers,
    )
    assert create_owner.status_code == 403


@pytest.mark.asyncio
async def test_only_owner_can_activate_an_owner_account(
    owner_client, user_factory, client_factory, db
) -> None:
    inactive_owner = await user_factory(
        username="inactiveowner",
        email="inactiveowner@example.com",
        role=RoleName.OWNER,
        is_active=False,
    )
    await user_factory(username="admin", role=RoleName.ADMIN)

    admin_client = client_factory()
    assert (
        await login(admin_client, "admin", TEST_PASSWORD)
    ).status_code == 200

    forbidden = await admin_client.post(
        f"/api/v1/users/{inactive_owner.id}/activate",
        headers=csrf_headers(admin_client),
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"

    await db.refresh(inactive_owner)
    assert inactive_owner.is_active is False

    allowed = await owner_client.post(
        f"/api/v1/users/{inactive_owner.id}/activate",
        headers=csrf_headers(owner_client),
    )
    assert allowed.status_code == 200
    assert allowed.json()["is_active"] is True


@pytest.mark.asyncio
async def test_last_owner_safeguard(owner, db) -> None:
    with pytest.raises(AppError) as exc_info:
        await user_service.ensure_not_last_owner(db, owner)
    assert exc_info.value.code == "last_owner"
    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_owner_cannot_deactivate_or_demote_self(owner_client, owner) -> None:
    deactivate = await owner_client.post(
        f"/api/v1/users/{owner.id}/deactivate",
        headers=csrf_headers(owner_client),
    )
    assert deactivate.status_code == 409
    assert deactivate.json()["error"]["code"] == "cannot_deactivate_self"

    demote = await owner_client.patch(
        f"/api/v1/users/{owner.id}",
        json={"role": "member"},
        headers=csrf_headers(owner_client),
    )
    assert demote.status_code == 403
    assert demote.json()["error"]["code"] == "cannot_change_own_role"


@pytest.mark.asyncio
async def test_deactivation_revokes_existing_sessions(
    owner_client, user_factory, client_factory
) -> None:
    member = await user_factory(username="member")
    member_client = client_factory()
    assert (
        await login(member_client, "member", TEST_PASSWORD)
    ).status_code == 200
    assert (await member_client.get("/api/v1/auth/me")).status_code == 200

    response = await owner_client.post(
        f"/api/v1/users/{member.id}/deactivate",
        headers=csrf_headers(owner_client),
    )
    assert response.status_code == 200
    assert (await member_client.get("/api/v1/auth/me")).status_code == 401


@pytest.mark.asyncio
async def test_role_change_revokes_sessions(
    owner_client, user_factory, client_factory
) -> None:
    member = await user_factory(username="member")
    member_client = client_factory()
    assert (
        await login(member_client, "member", TEST_PASSWORD)
    ).status_code == 200

    promoted = await owner_client.patch(
        f"/api/v1/users/{member.id}",
        json={"role": "admin"},
        headers=csrf_headers(owner_client),
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"
    assert (await member_client.get("/api/v1/auth/me")).status_code == 401


@pytest.mark.asyncio
async def test_user_listing_pagination_and_search(owner_client, user_factory) -> None:
    await user_factory(username="alpha", email="alpha@example.com")
    await user_factory(username="beta", email="beta@example.com")

    response = await owner_client.get("/api/v1/users?limit=1&offset=0")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 3  # owner + two members
    assert len(body["items"]) == 1

    search = await owner_client.get("/api/v1/users?search=alpha")
    assert search.status_code == 200
    assert [item["username"] for item in search.json()["items"]] == ["alpha"]


@pytest.mark.asyncio
async def test_owner_can_create_second_owner(owner_client, db) -> None:
    response = await owner_client.post(
        "/api/v1/users",
        json=_new_user_payload(
            username="owner2",
            email="owner2@example.com",
            role="owner",
        ),
        headers=csrf_headers(owner_client),
    )
    assert response.status_code == 201
    assert response.json()["role"] == "owner"

    owner_count = await db.scalar(
        select(func.count(User.id)).where(User.username == "owner2")
    )
    assert owner_count == 1
