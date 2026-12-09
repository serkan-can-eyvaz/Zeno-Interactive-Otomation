"""Shared test helpers."""

from __future__ import annotations

from httpx import AsyncClient

from app.core.config import settings

OWNER_PASSWORD = "Own3r-Passw0rd!2026"
TEST_PASSWORD = "Member-Passw0rd!2026"
NEW_PASSWORD = "New-Passw0rd!2026x"


async def login(
    client: AsyncClient, identifier: str, password: str
) -> object:
    return await client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password},
    )


def csrf_headers(client: AsyncClient) -> dict[str, str]:
    token = client.cookies.get(settings.csrf_cookie_name)
    return {"X-CSRF-Token": token} if token else {}
