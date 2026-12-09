"""Team Manager foundation tests."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.audit import AuditLog
from tests.helpers import TEST_PASSWORD, csrf_headers, login


@pytest.mark.asyncio
async def test_owner_creates_team(owner_client) -> None:
    response = await owner_client.post(
        "/api/v1/teams",
        json={"name": "Art Team", "description": "Visual production"},
        headers=csrf_headers(owner_client),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Art Team"
    assert body["slug"] == "art-team"


@pytest.mark.asyncio
async def test_team_creation_requires_csrf(owner_client) -> None:
    response = await owner_client.post(
        "/api/v1/teams", json={"name": "No CSRF"}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


@pytest.mark.asyncio
async def test_member_and_viewer_can_view_teams(
    owner_client, user_factory, client_factory
) -> None:
    created = await owner_client.post(
        "/api/v1/teams",
        json={"name": "Art Team"},
        headers=csrf_headers(owner_client),
    )
    assert created.status_code == 201
    team_id = created.json()["id"]

    for role_name in ("member", "viewer"):
        await user_factory(username=role_name)
        reader = client_factory()
        assert (
            await login(reader, role_name, TEST_PASSWORD)
        ).status_code == 200
        assert (await reader.get("/api/v1/teams")).status_code == 200
        assert (
            await reader.get(f"/api/v1/teams/{team_id}/members")
        ).status_code == 200

    # Members cannot create teams.
    member = client_factory()
    assert (await login(member, "member", TEST_PASSWORD)).status_code == 200
    forbidden = await member.post(
        "/api/v1/teams",
        json={"name": "Nope"},
        headers=csrf_headers(member),
    )
    assert forbidden.status_code == 403


@pytest.mark.asyncio
async def test_membership_lifecycle(
    owner_client, user_factory, db
) -> None:
    member = await user_factory(username="artist")
    team = await owner_client.post(
        "/api/v1/teams",
        json={"name": "Art Team"},
        headers=csrf_headers(owner_client),
    )
    team_id = team.json()["id"]
    headers = csrf_headers(owner_client)

    added = await owner_client.post(
        f"/api/v1/teams/{team_id}/members",
        json={"user_id": str(member.id), "team_role": "member"},
        headers=headers,
    )
    assert added.status_code == 201, added.text
    membership_id = added.json()["id"]
    assert added.json()["user"]["username"] == "artist"
    assert added.json()["status"] == "active"

    duplicate = await owner_client.post(
        f"/api/v1/teams/{team_id}/members",
        json={"user_id": str(member.id)},
        headers=headers,
    )
    assert duplicate.status_code == 409

    updated = await owner_client.patch(
        f"/api/v1/teams/{team_id}/members/{membership_id}",
        json={"team_role": "lead"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["team_role"] == "lead"

    deactivated = await owner_client.post(
        f"/api/v1/teams/{team_id}/members/{membership_id}/deactivate",
        headers=headers,
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "inactive"

    active_only = await owner_client.get(
        f"/api/v1/teams/{team_id}/members"
    )
    assert active_only.json()["total"] == 0

    with_inactive = await owner_client.get(
        f"/api/v1/teams/{team_id}/members?include_inactive=true"
    )
    assert with_inactive.json()["total"] == 1

    audit_entries = (
        await db.scalars(
            select(AuditLog).where(
                AuditLog.event_type == "team_membership_changed"
            )
        )
    ).all()
    assert len(audit_entries) >= 3
    details = [entry.detail or {} for entry in audit_entries]
    assert any(item.get("action") == "added" for item in details)
    assert any(item.get("action") == "updated" for item in details)
    assert any(item.get("action") == "deactivated" for item in details)


@pytest.mark.asyncio
async def test_membership_requires_user_and_team(
    owner_client, user_factory
) -> None:
    team = await owner_client.post(
        "/api/v1/teams",
        json={"name": "Art Team"},
        headers=csrf_headers(owner_client),
    )
    team_id = team.json()["id"]

    missing_user = await owner_client.post(
        f"/api/v1/teams/{team_id}/members",
        json={"user_id": "00000000-0000-0000-0000-000000000000"},
        headers=csrf_headers(owner_client),
    )
    assert missing_user.status_code == 404

    missing_team = await owner_client.get(
        "/api/v1/teams/00000000-0000-0000-0000-000000000000/members"
    )
    assert missing_team.status_code == 404
