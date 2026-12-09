"""User management business logic, including owner safeguards."""

from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.context import RequestContext
from app.core.enums import AuditEventType, AuditResult, RoleName
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.db.locking import acquire_owner_governance_lock
from app.models.role import Role
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate
from app.services import audit_service, auth_service

_CONFLICT_MESSAGE = "A user with this email or username already exists."


def _conflict() -> AppError:
    return AppError(_CONFLICT_MESSAGE, code="conflict", status_code=409)


def _forbidden(message: str, code: str = "forbidden") -> AppError:
    return AppError(message, code=code, status_code=403)


def _not_found() -> AppError:
    return AppError("User not found.", code="not_found", status_code=404)


async def get_role(db: AsyncSession, role: RoleName) -> Role:
    role_row = await db.scalar(select(Role).where(Role.name == role.value))
    if role_row is None:
        raise AppError(
            "Role configuration is missing.",
            code="role_missing",
            status_code=500,
        )
    return role_row


async def get_user(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await db.scalar(
        select(User)
        .options(selectinload(User.role))
        .where(User.id == user_id)
    )
    if user is None:
        raise _not_found()
    return user


async def _reload_user(db: AsyncSession, user_id: uuid.UUID) -> User:
    """Re-read a user (and role) inside the current lock-protected transaction.

    ``populate_existing`` forces a fresh read even if the object is already in
    the identity map, so decisions are based on committed state after waiting
    for the advisory lock.
    """
    user = await db.scalar(
        select(User)
        .options(selectinload(User.role))
        .where(User.id == user_id)
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise _not_found()
    return user


async def list_users(
    db: AsyncSession,
    *,
    limit: int,
    offset: int,
    search: str | None = None,
    is_active: bool | None = None,
) -> tuple[list[User], int]:
    filters = []
    if search:
        pattern = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(User.username).like(pattern),
                func.lower(User.email).like(pattern),
                func.lower(User.first_name).like(pattern),
                func.lower(User.last_name).like(pattern),
            )
        )
    if is_active is not None:
        filters.append(User.is_active.is_(is_active))

    total = await db.scalar(select(func.count(User.id)).where(*filters)) or 0
    users = await db.scalars(
        select(User)
        .options(selectinload(User.role))
        .where(*filters)
        .order_by(User.created_at, User.username)
        .limit(limit)
        .offset(offset)
    )
    return list(users), total


async def create_user(
    db: AsyncSession,
    *,
    data: UserCreate,
    actor: User,
    context: RequestContext,
) -> User:
    if data.role == RoleName.OWNER:
        # Serialize owner creation with demotions/deactivations and bootstrap.
        await acquire_owner_governance_lock(db)
        actor = await _reload_user(db, actor.id)
        if actor.role.name != RoleName.OWNER.value:
            raise _forbidden("Only an owner can create another owner.")

    role = await get_role(db, data.role)
    user = User(
        first_name=data.first_name,
        last_name=data.last_name,
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password),
        role=role,
        role_id=role.id,
        is_active=True,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _conflict()

    await audit_service.record(
        db,
        event_type=AuditEventType.USER_CREATED,
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=actor.id,
        resource_type="user",
        resource_id=str(user.id),
        detail={"role": role.name},
    )
    await db.commit()
    return user


async def update_user(
    db: AsyncSession,
    *,
    target: User,
    data: UserUpdate,
    actor: User,
    context: RequestContext,
) -> User:
    changed_fields: list[str] = []

    if data.role is not None:
        # Any role change is serialized against other owner-governance
        # operations, then the target/actor are re-read from committed state.
        await acquire_owner_governance_lock(db)
        target = await _reload_user(db, target.id)
        actor = await _reload_user(db, actor.id)

    if (
        target.id != actor.id
        and target.role.name == RoleName.OWNER.value
        and actor.role.name != RoleName.OWNER.value
    ):
        raise _forbidden("Only an owner can modify an owner account.")

    if data.role is not None:
        if target.id == actor.id:
            raise _forbidden(
                "Users cannot change their own role.",
                code="cannot_change_own_role",
            )
        if actor.role.name != RoleName.OWNER.value and (
            target.role.name == RoleName.OWNER.value
            or data.role == RoleName.OWNER
        ):
            raise _forbidden(
                "Only an owner can manage owner accounts or grant the owner role."
            )
        if (
            target.role.name == RoleName.OWNER.value
            and data.role != RoleName.OWNER
        ):
            await ensure_not_last_owner(db, target)

        new_role = await get_role(db, data.role)
        if new_role.id != target.role_id:
            previous_role = target.role.name
            target.role = new_role
            target.role_id = new_role.id
            changed_fields.append("role")

            revoked = await auth_service.revoke_all_sessions(
                db,
                user_id=target.id,
            )
            await audit_service.record(
                db,
                event_type=AuditEventType.ROLE_CHANGED,
                result=AuditResult.SUCCESS,
                context=context,
                actor_user_id=actor.id,
                resource_type="user",
                resource_id=str(target.id),
                detail={
                    "from": previous_role,
                    "to": new_role.name,
                    "sessions_revoked": revoked,
                },
            )

    if data.first_name is not None and data.first_name != target.first_name:
        target.first_name = data.first_name
        changed_fields.append("first_name")
    if data.last_name is not None and data.last_name != target.last_name:
        target.last_name = data.last_name
        changed_fields.append("last_name")
    if data.email is not None and data.email != target.email:
        target.email = data.email
        changed_fields.append("email")

    if changed_fields:
        await audit_service.record(
            db,
            event_type=AuditEventType.USER_UPDATED,
            result=AuditResult.SUCCESS,
            context=context,
            actor_user_id=actor.id,
            resource_type="user",
            resource_id=str(target.id),
            detail={"fields": sorted(changed_fields)},
        )

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise _conflict()

    return target


async def set_active(
    db: AsyncSession,
    *,
    target: User,
    active: bool,
    actor: User,
    context: RequestContext,
) -> User:
    if not active:
        # Lock before reading owner state; deactivation can remove an owner.
        await acquire_owner_governance_lock(db)
        target = await _reload_user(db, target.id)
        actor = await _reload_user(db, actor.id)

        if target.id == actor.id:
            raise AppError(
                "You cannot deactivate your own account.",
                code="cannot_deactivate_self",
                status_code=409,
            )
        if (
            actor.role.name != RoleName.OWNER.value
            and target.role.name == RoleName.OWNER.value
        ):
            raise _forbidden("Only an owner can deactivate an owner account.")
        if target.role.name == RoleName.OWNER.value:
            await ensure_not_last_owner(db, target)
    else:
        # Enforced in the service layer, not only at the endpoint, so every
        # caller (API, future workers, CLI) gets the same rule.
        if (
            target.role.name == RoleName.OWNER.value
            and actor.role.name != RoleName.OWNER.value
        ):
            raise _forbidden("Only an owner can activate an owner account.")

    if target.is_active == active:
        return target

    target.is_active = active

    if not active:
        revoked = await auth_service.revoke_all_sessions(
            db,
            user_id=target.id,
        )
        await audit_service.record(
            db,
            event_type=AuditEventType.SESSION_REVOKED,
            result=AuditResult.SUCCESS,
            context=context,
            actor_user_id=actor.id,
            resource_type="user",
            resource_id=str(target.id),
            detail={"reason": "account_deactivated", "count": revoked},
        )

    await audit_service.record(
        db,
        event_type=(
            AuditEventType.USER_ACTIVATED
            if active
            else AuditEventType.USER_DEACTIVATED
        ),
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=actor.id,
        resource_type="user",
        resource_id=str(target.id),
    )
    await db.commit()
    return target


async def revoke_user_sessions(
    db: AsyncSession,
    *,
    target: User,
    actor: User,
    context: RequestContext,
) -> int:
    if (
        actor.role.name != RoleName.OWNER.value
        and target.role.name == RoleName.OWNER.value
    ):
        raise _forbidden("Only an owner can revoke an owner's sessions.")

    revoked = await auth_service.revoke_all_sessions(
        db,
        user_id=target.id,
    )
    await audit_service.record(
        db,
        event_type=AuditEventType.SESSION_REVOKED,
        result=AuditResult.SUCCESS,
        context=context,
        actor_user_id=actor.id,
        resource_type="user",
        resource_id=str(target.id),
        detail={"reason": "admin_action", "count": revoked},
    )
    await db.commit()
    return revoked


async def ensure_not_last_owner(db: AsyncSession, target: User) -> None:
    """Refuse to remove the only active owner.

    Callers must hold ``acquire_owner_governance_lock`` in the same
    transaction so the count and the subsequent mutation are atomic.
    """
    if target.role.name != RoleName.OWNER.value or not target.is_active:
        return

    owner_count = (
        await db.scalar(
            select(func.count(User.id))
            .join(Role, User.role_id == Role.id)
            .where(
                Role.name == RoleName.OWNER.value,
                User.is_active.is_(True),
            )
        )
        or 0
    )
    if owner_count <= 1:
        raise AppError(
            "At least one active owner must remain.",
            code="last_owner",
            status_code=409,
        )
