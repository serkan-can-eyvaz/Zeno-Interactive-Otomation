"""Read-only audit log endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_permission
from app.core.enums import AuditResult
from app.core.permissions import Permission
from app.db.session import get_session
from app.models.audit import AuditLog
from app.schemas.audit import AuditLogResponse, PaginatedAuditLogs

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=PaginatedAuditLogs)
async def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    event_type: str | None = Query(default=None, max_length=64),
    result: AuditResult | None = Query(default=None),
    _: AuthContext = Depends(require_permission(Permission.AUDIT_VIEW)),
    db: AsyncSession = Depends(get_session),
) -> PaginatedAuditLogs:
    filters = []
    if event_type:
        filters.append(AuditLog.event_type == event_type)
    if result is not None:
        filters.append(AuditLog.result == result.value)

    total = await db.scalar(select(func.count(AuditLog.id)).where(*filters)) or 0
    entries = await db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return PaginatedAuditLogs(
        items=[AuditLogResponse.from_entry(entry) for entry in entries],
        total=total,
        limit=limit,
        offset=offset,
    )
