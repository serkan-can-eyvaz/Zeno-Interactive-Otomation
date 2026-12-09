"""Central, append-only audit logging service.

All audit writes must go through ``record``. Callers pass already-safe detail
data; passwords, tokens and other secrets must never be included.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import RequestContext
from app.core.enums import AuditEventType, AuditResult
from app.models.audit import AuditLog


async def record(
    db: AsyncSession,
    *,
    event_type: AuditEventType,
    result: AuditResult,
    context: RequestContext | None = None,
    actor_user_id: uuid.UUID | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an audit entry to the current transaction.

    The caller owns the commit so an audit row stays consistent with the
    business change it describes.
    """
    entry = AuditLog(
        actor_user_id=actor_user_id,
        event_type=event_type.value,
        resource_type=resource_type,
        resource_id=resource_id,
        result=result.value,
        request_id=context.request_id if context else None,
        ip_address=context.ip_address if context else None,
        detail=detail,
    )
    db.add(entry)
    await db.flush()
    return entry
