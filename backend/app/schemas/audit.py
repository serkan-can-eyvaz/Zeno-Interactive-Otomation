"""Audit log read schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class AuditLogResponse(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    event_type: str
    resource_type: str | None
    resource_id: str | None
    result: str
    request_id: str | None
    ip_address: str | None
    detail: dict | None
    created_at: datetime

    @classmethod
    def from_entry(cls, entry: object) -> "AuditLogResponse":
        return cls(
            id=entry.id,  # type: ignore[attr-defined]
            actor_user_id=entry.actor_user_id,  # type: ignore[attr-defined]
            event_type=entry.event_type,  # type: ignore[attr-defined]
            resource_type=entry.resource_type,  # type: ignore[attr-defined]
            resource_id=entry.resource_id,  # type: ignore[attr-defined]
            result=entry.result,  # type: ignore[attr-defined]
            request_id=entry.request_id,  # type: ignore[attr-defined]
            ip_address=entry.ip_address,  # type: ignore[attr-defined]
            detail=entry.detail,  # type: ignore[attr-defined]
            created_at=entry.created_at,  # type: ignore[attr-defined]
        )


class PaginatedAuditLogs(BaseModel):
    items: list[AuditLogResponse]
    total: int
    limit: int
    offset: int
