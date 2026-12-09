"""Tests for unexpected (HTTP 500) error handling."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app

BOOM_PATH = "/__tests__/boom"
SECRET_DETAIL = "sensitive-internal-detail"


def _raise_unexpected_error() -> None:
    raise RuntimeError(SECRET_DETAIL)


@pytest.fixture
def boom_route() -> Iterator[None]:
    """Register a temporary route that raises an unexpected exception."""
    app.add_api_route(BOOM_PATH, _raise_unexpected_error, include_in_schema=False)
    try:
        yield
    finally:
        app.router.routes[:] = [
            route
            for route in app.router.routes
            if getattr(route, "path", None) != BOOM_PATH
        ]


def test_unexpected_error_returns_structured_envelope(
    boom_route: Any,
) -> None:
    # raise_server_exceptions=False lets the registered 500 handler answer
    # instead of re-raising inside the test client.
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(BOOM_PATH)

    assert response.status_code == 500
    body = response.json()

    assert body["error"]["code"] == "internal_error"
    assert body["error"]["message"] == "An unexpected internal error occurred."
    assert body["error"]["details"] is None
    assert body["error"]["request_id"]


def test_unexpected_error_returns_request_id_header(
    boom_route: Any,
) -> None:
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(BOOM_PATH)

    request_id = response.headers.get("X-Request-ID")
    assert request_id
    assert response.json()["error"]["request_id"] == request_id


def test_unexpected_error_does_not_leak_internal_details(
    boom_route: Any,
) -> None:
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(BOOM_PATH)

    assert SECRET_DETAIL not in response.text
    assert "Traceback" not in response.text
    assert "RuntimeError" not in response.text
