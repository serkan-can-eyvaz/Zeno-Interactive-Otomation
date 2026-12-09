"""Tests for the liveness endpoint and error envelope.

The readiness endpoint (which requires PostgreSQL) is verified through the
Docker Compose health checks rather than in these unit tests.
"""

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
