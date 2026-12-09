"""Shared FastAPI dependencies: request context, authentication, RBAC, CSRF."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.context import RequestContext
from app.core.exceptions import AppError
from app.core.permissions import Permission, role_has_permission
from app.core.security import csrf_tokens_match
from app.db.session import get_session
from app.models.user import User, UserSession
from app.services import auth_service


@dataclass
class AuthContext:
    user: User
    session: UserSession


def get_request_context(request: Request) -> RequestContext:
    client = request.client
    return RequestContext(
        request_id=getattr(request.state, "request_id", None),
        ip_address=client.host if client else None,
        user_agent=request.headers.get("user-agent"),
    )


def _unauthenticated() -> AppError:
    return AppError(
        "Authentication required.",
        code="unauthenticated",
        status_code=401,
    )


async def get_auth_context(
    request: Request,
    db: AsyncSession = Depends(get_session),
) -> AuthContext:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise _unauthenticated()

    found = await auth_service.get_session_and_user(db, raw_token)
    if found is None:
        raise _unauthenticated()

    session, user = found
    return AuthContext(user=user, session=session)


async def get_current_user(
    ctx: AuthContext = Depends(get_auth_context),
) -> User:
    return ctx.user


def require_permission(
    permission: Permission,
) -> Callable[..., object]:
    """Build a dependency that enforces a central RBAC permission."""

    async def dependency(
        ctx: AuthContext = Depends(get_auth_context),
    ) -> AuthContext:
        if not role_has_permission(ctx.user.role.name, permission):
            raise AppError(
                "You do not have permission to perform this action.",
                code="forbidden",
                status_code=403,
            )
        return ctx

    return dependency


async def require_csrf(request: Request) -> None:
    """Double-submit cookie CSRF validation for unsafe methods.

    The browser must echo the non-HttpOnly CSRF cookie in the
    ``X-CSRF-Token`` header. Requests without a session cookie are left to
    the authentication dependency, which returns 401.
    """
    if settings.session_cookie_name not in request.cookies:
        return

    if not csrf_tokens_match(
        request.cookies.get(settings.csrf_cookie_name),
        request.headers.get("X-CSRF-Token"),
    ):
        raise AppError(
            "CSRF validation failed.",
            code="csrf_failed",
            status_code=403,
        )
