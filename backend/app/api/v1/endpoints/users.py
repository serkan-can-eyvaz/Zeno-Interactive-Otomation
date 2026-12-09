"""User management endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthContext,
    get_auth_context,
    get_request_context,
    require_csrf,
    require_permission,
)
from app.core.context import RequestContext
from app.core.exceptions import AppError
from app.core.permissions import Permission, role_has_permission
from app.db.session import get_session
from app.schemas.user import (
    PaginatedUsers,
    UserCreate,
    UserResponse,
    UserUpdate,
)
from app.services import user_service

router = APIRouter(prefix="/users", tags=["users"])


def _forbidden() -> AppError:
    return AppError(
        "You do not have permission to perform this action.",
        code="forbidden",
        status_code=403,
    )


def _ensure_can_view(ctx: AuthContext, target_id: uuid.UUID) -> None:
    if target_id == ctx.user.id:
        return
    if not role_has_permission(ctx.user.role.name, Permission.USERS_VIEW):
        raise _forbidden()


def _ensure_can_update(ctx: AuthContext, target_id: uuid.UUID) -> None:
    if target_id == ctx.user.id:
        return
    if not role_has_permission(ctx.user.role.name, Permission.USERS_UPDATE):
        raise _forbidden()


@router.get("", response_model=PaginatedUsers)
async def list_users(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=100),
    is_active: bool | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission(Permission.USERS_VIEW)),
    db: AsyncSession = Depends(get_session),
) -> PaginatedUsers:
    users, total = await user_service.list_users(
        db,
        limit=limit,
        offset=offset,
        search=search,
        is_active=is_active,
    )
    return PaginatedUsers(
        items=[UserResponse.from_user(user) for user in users],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_user(
    payload: UserCreate,
    ctx: AuthContext = Depends(require_permission(Permission.USERS_CREATE)),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> UserResponse:
    user = await user_service.create_user(
        db, data=payload, actor=ctx.user, context=context
    )
    return UserResponse.from_user(user)


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_session),
) -> UserResponse:
    _ensure_can_view(ctx, user_id)
    user = await user_service.get_user(db, user_id)
    return UserResponse.from_user(user)


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_csrf)],
)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> UserResponse:
    _ensure_can_update(ctx, user_id)
    target = await user_service.get_user(db, user_id)
    user = await user_service.update_user(
        db,
        target=target,
        data=payload,
        actor=ctx.user,
        context=context,
    )
    return UserResponse.from_user(user)


@router.post(
    "/{user_id}/deactivate",
    response_model=UserResponse,
    dependencies=[Depends(require_csrf)],
)
async def deactivate_user(
    user_id: uuid.UUID,
    ctx: AuthContext = Depends(
        require_permission(Permission.USERS_DEACTIVATE)
    ),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> UserResponse:
    target = await user_service.get_user(db, user_id)
    user = await user_service.set_active(
        db,
        target=target,
        active=False,
        actor=ctx.user,
        context=context,
    )
    return UserResponse.from_user(user)


@router.post(
    "/{user_id}/activate",
    response_model=UserResponse,
    dependencies=[Depends(require_csrf)],
)
async def activate_user(
    user_id: uuid.UUID,
    ctx: AuthContext = Depends(
        require_permission(Permission.USERS_DEACTIVATE)
    ),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> UserResponse:
    target = await user_service.get_user(db, user_id)
    user = await user_service.set_active(
        db,
        target=target,
        active=True,
        actor=ctx.user,
        context=context,
    )
    return UserResponse.from_user(user)


@router.post(
    "/{user_id}/revoke-sessions",
    dependencies=[Depends(require_csrf)],
)
async def revoke_user_sessions(
    user_id: uuid.UUID,
    ctx: AuthContext = Depends(
        require_permission(Permission.USERS_REVOKE_SESSIONS)
    ),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> dict[str, int | str]:
    target = await user_service.get_user(db, user_id)
    revoked = await user_service.revoke_user_sessions(
        db, target=target, actor=ctx.user, context=context
    )
    return {"message": "Sessions revoked.", "revoked": revoked}
