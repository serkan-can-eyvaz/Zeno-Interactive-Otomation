"""Authentication, current-user and session endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthContext,
    get_auth_context,
    get_request_context,
    require_csrf,
)
from app.core.config import settings
from app.core.context import RequestContext
from app.core.exceptions import AppError
from app.core.permissions import permissions_for_role
from app.db.session import get_session
from app.models.user import UserSession
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    MeResponse,
    MessageResponse,
    PasswordChangeRequest,
    SessionListResponse,
    SessionResponse,
)
from app.schemas.user import UserResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _max_age() -> int:
    return settings.session_ttl_hours * 3600


def _set_auth_cookies(response: Response, session_token: str, csrf_token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session_token,
        max_age=_max_age(),
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        max_age=_max_age(),
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        samesite="lax",
    )


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> LoginResponse:
    user, session_token, csrf_token = await auth_service.login(
        db,
        identifier=payload.identifier,
        password=payload.password,
        context=context,
    )
    _set_auth_cookies(response, session_token, csrf_token)
    return LoginResponse(
        user=UserResponse.from_user(user),
        csrf_token=csrf_token,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    dependencies=[Depends(require_csrf)],
)
async def logout(
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    await auth_service.logout(
        db, session=ctx.session, user=ctx.user, context=context
    )
    _clear_auth_cookies(response)
    return MessageResponse(message="Logged out.")


@router.get("/me", response_model=MeResponse)
async def me(ctx: AuthContext = Depends(get_auth_context)) -> MeResponse:
    permissions = sorted(
        permission.value
        for permission in permissions_for_role(ctx.user.role.name)
    )
    return MeResponse(
        user=UserResponse.from_user(ctx.user),
        permissions=permissions,
    )


@router.post(
    "/change-password",
    response_model=MessageResponse,
    dependencies=[Depends(require_csrf)],
)
async def change_password(
    payload: PasswordChangeRequest,
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    revoked = await auth_service.change_password(
        db,
        user=ctx.user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        context=context,
    )
    _clear_auth_cookies(response)
    return MessageResponse(
        message=(
            "Password changed. All sessions were revoked; please log in again."
            f" ({revoked} session(s) revoked)"
        )
    )


@router.get("/sessions", response_model=SessionListResponse)
async def list_sessions(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_session),
) -> SessionListResponse:
    sessions = await auth_service.list_active_sessions(db, user_id=ctx.user.id)
    return SessionListResponse(
        items=[
            SessionResponse(
                id=session.id,
                created_at=session.created_at,
                expires_at=session.expires_at,
                ip_address=session.ip_address,
                user_agent=session.user_agent,
                is_current=session.id == ctx.session.id,
            )
            for session in sessions
        ]
    )


@router.delete(
    "/sessions/{session_id}",
    response_model=MessageResponse,
    dependencies=[Depends(require_csrf)],
)
async def revoke_own_session(
    session_id: uuid.UUID,
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_session),
    context: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    session = await db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == ctx.user.id,
        )
    )
    if session is None:
        raise AppError(
            "Session not found.", code="not_found", status_code=404
        )

    await auth_service.revoke_session(
        db,
        session=session,
        actor_user_id=ctx.user.id,
        context=context,
        reason="user_action",
    )
    if session.id == ctx.session.id:
        _clear_auth_cookies(response)
    return MessageResponse(message="Session revoked.")
