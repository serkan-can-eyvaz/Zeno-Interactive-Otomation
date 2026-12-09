"""Per-request metadata passed to services and the audit log."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RequestContext:
    request_id: str | None
    ip_address: str | None
    user_agent: str | None
