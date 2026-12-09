"""Authentication, session lifecycle and password changes."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.context import RequestContext
from app.core.enums import AuditEventType, AuditResult
from app.core.exceptions import AppError
from app.core.rate_limit import LoginRateLimiter
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    generate_csrf_token,
    generate_session_token,
    hash_password,
    hash_session_token,
    password_needs_rehash,
    verify_password,
)
from app.models.user import User, UserSession
from app.services import audit_service

login_rate_limiter = LoginRateLimiter(
    max_attempts=settings.auth_max_login_attempts,
    window_seconds=settings.auth_rate_limit_window_seconds,
)


def _invalid_credentials() -> AppError:
    # The same message is used for unknown users, wrong passwords and
    # inactive accounts to avoid account enumeration.
    return AppError(
        "Invalid username or password.",
        code="invalid_credentials",
        status_code=401,
    )


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def _record_login_failure(
    db: AsyncSession,
    context: RequestContext,
    *,
    user: User | None,
    reason: str,
) -> None:
    await audit_service.record(
        db,
        event_type=AuditEventType.LOGIN_FAILURE,
        result=AuditResult.FAILURE,
        context=context,
        actor_user_id=None,
        resource_type="user",
        resource_id=str(user.id) if user else None,
        detail={"reason": reason},
    )
    await db.commit()


async def login(
    db: AsyncSession,
    *,
    identifier: str,
    password: str,
    context: RequestContext,
) -> tuple[User, str, str]:
    """Authenticate a user and start a server-side session.

    Returns ``(user, raw_session_token, csrf_token)``. Only the hashed token
    is persisted.
    """
    normalized = identifier.strip().lower()
    rate_key = f"{normalized}:{context.ip_address or 'unknown'}"

    retry_after = login_rate_limiter.retry_after(rate_key)
    if retry_after:
        await _record_login_failure(
            db, context, user=None, reason="rate_limited"
        )
        raise AppError(
            "Too many login attempts. Try again later.",
            code="rate_limited",
            status_code=429,
            details={"retry_after_seconds": retry_after},
        )

    user = await db.scalar(
        select(User)
        .options(selectinload(User.role))
        .where(or_(User.username == normalized, User.email == normalized))
    )

    if user is None:
        # Equalize timing with a real Argon2 verification.
        verify_password(DUMMY_PASSWORD_HASH, password)
        login_rate_limiter.record_failure(rate_key)
        await _record_login_failure(
            db, context, user=None, reason="invalid_credentials"
        )
        raise _invalid_credentials()

    if not verify_password(user.password_hash, password):
        login_rate_limiter.record_failure(rate_key)
        await _record_login_failure(
            db, context, user=user, reason="invalid_credentials"
        )
        raise _invalid_credentials()

    if not user.is_active:
        login_rate_limiter.record_failure(rate_key)
        await _record_login_failure(
            db, context, user=user, reason="invalid_credentials"
        )
        raise _invalid_credentials()

    login_rate_limiter.reset(rate_key)

    raw_token = generate_session_token()
    csrf_token = generate_csrf_token()
    now = _utcnow()

    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_session_token(raw_token),
            expires_at=now + timedelta(hours=settings.session_ttl_hours),
            ip_address=context.ip_address,
            user_agent=(context.user_agent or "")[:512] or None,
        )
    )
    user.last_login_at = now
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    await audit_service.record(
        db,
        event_type=AuditEventType.LOGIN_SUCCESS,
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
    )
    await db.commit()

    return user, raw_token, csrf_token


async def get_session_and_user(
    db: AsyncSession, raw_token: str
) -> tuple[UserSession, User] | None:
    """Resolve an active session and its active user."""
    now = _utcnow()
    session = await db.scalar(
        select(UserSession).where(
            UserSession.token_hash == hash_session_token(raw_token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )
    if session is None:
        return None

    user = await db.scalar(
        select(User)
        .options(selectinload(User.role))
        .where(User.id == session.user_id)
    )
    if user is None or not user.is_active:
        return None

    return session, user


async def logout(
    db: AsyncSession,
    *,
    session: UserSession,
    user: User,
    context: RequestContext,
) -> None:
    if session.revoked_at is None:
        session.revoked_at = _utcnow()

    await audit_service.record(
        db,
        event_type=AuditEventType.LOGOUT,
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=user.id,
        resource_type="session",
        resource_id=str(session.id),
    )
    await db.commit()


async def change_password(
    db: AsyncSession,
    *,
    user: User,
    current_password: str,
    new_password: str,
    context: RequestContext,
) -> int:
    """Change a password and revoke every active session.

    Returns the number of revoked sessions.
    """
    if not verify_password(user.password_hash, current_password):
        raise AppError(
            "Current password is incorrect.",
            code="invalid_password",
            status_code=400,
        )

    if current_password == new_password:
        raise AppError(
            "New password must be different from the current password.",
            code="password_reuse",
            status_code=400,
        )

    now = _utcnow()
    user.password_hash = hash_password(new_password)

    result = await db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    revoked = result.rowcount or 0

    await audit_service.record(
        db,
        event_type=AuditEventType.PASSWORD_CHANGED,
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
        detail={"sessions_revoked": revoked},
    )
    await audit_service.record(
        db,
        event_type=AuditEventType.SESSION_REVOKED,
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
        detail={"reason": "password_change", "count": revoked},
    )
    await db.commit()
    return revoked


async def list_active_sessions(
    db: AsyncSession, *, user_id: uuid.UUID
) -> list[UserSession]:
    now = _utcnow()
    sessions = await db.scalars(
        select(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
        .order_by(UserSession.created_at.desc())
    )
    return list(sessions)


async def revoke_session(
    db: AsyncSession,
    *,
    session: UserSession,
    actor_user_id: uuid.UUID,
    context: RequestContext,
    reason: str = "user_action",
) -> None:
    if session.revoked_at is None:
        session.revoked_at = _utcnow()

    await audit_service.record(
        db,
        event_type=AuditEventType.SESSION_REVOKED,
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=actor_user_id,
        resource_type="session",
        resource_id=str(session.id),
        detail={"reason": reason},
    )
    await db.commit()


async def revoke_all_sessions(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
) -> int:
    """Revoke all active sessions for a user; caller commits and audits."""
    result = await db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=_utcnow())
    )
    return result.rowcount or 0
