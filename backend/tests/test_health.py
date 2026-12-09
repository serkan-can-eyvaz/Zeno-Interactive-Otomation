"""Tests for the liveness and readiness endpoints, and the error envelope."""

from typing import Any

from fastapi.testclient import TestClient

from app.main import app


def test_liveness_returns_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "Zeno Control Center"


def test_request_id_header_is_present() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.headers.get("X-Request-ID")


def test_unknown_route_uses_error_envelope() -> None:
    with TestClient(app) as client:
        response = client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert "request_id" in body["error"]


def test_readiness_returns_200_when_database_is_available(
    monkeypatch: Any,
) -> None:
    async def fake_check_database() -> dict[str, object]:
        return {"status": "ok", "latency_ms": 1.23}

    monkeypatch.setattr(
        "app.api.v1.endpoints.health.check_database", fake_check_database
    )

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["database"]["latency_ms"] == 1.23
    assert body["checks"]["database"]["error"] is None


def test_readiness_returns_503_when_database_is_unavailable(
    monkeypatch: Any,
) -> None:
    async def fake_check_database() -> dict[str, object]:
        return {
            "status": "error",
            "latency_ms": 2.5,
            "error": "OperationalError",
        }

    monkeypatch.setattr(
        "app.api.v1.endpoints.health.check_database", fake_check_database
    )

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"]["status"] == "error"
    assert body["checks"]["database"]["error"] == "OperationalError"
