"""One-time creation of the first Owner account."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditEventType, AuditResult, RoleName
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.db.locking import acquire_owner_governance_lock
from app.models.user import User
from app.schemas.user import UserCreate
from app.services import audit_service
from app.services.user_service import get_role


class BootstrapError(Exception):
    """Raised when bootstrap is unsafe or the input is invalid."""


async def create_first_owner(
    db: AsyncSession,
    *,
    username: str,
    email: str,
    password: str,
    first_name: str,
    last_name: str,
) -> User:
    """Create the first owner if and only if the user table is empty.

    Once any account exists the bootstrap path is permanently disabled, so a
    second invocation can never overwrite or duplicate the initial owner.

    A transaction-scoped advisory lock is taken before the count check. Two
    concurrent bootstrap attempts are therefore serialized: the first creates
    the owner and commits; the second observes the committed row, fails safely
    and rolls back.
    """
    try:
        payload = UserCreate(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            role=RoleName.OWNER,
        )
    except Exception as exc:  # pydantic ValidationError -> safe message
        raise BootstrapError(f"Invalid bootstrap values: {exc}") from exc

    # Must happen before the user-count check; released on commit/rollback.
    await acquire_owner_governance_lock(db)

    try:
        user_count = await db.scalar(select(func.count(User.id))) or 0
        if user_count > 0:
            raise BootstrapError(
                "Bootstrap is disabled: the database already contains users."
            )

        role = await get_role(db, RoleName.OWNER)
        user = User(
            first_name=payload.first_name,
            last_name=payload.last_name,
            username=payload.username,
            email=payload.email,
            password_hash=hash_password(payload.password),
            role=role,
            role_id=role.id,
            is_active=True,
        )
        db.add(user)
        await db.flush()

        await audit_service.record(
            db,
            event_type=AuditEventType.BOOTSTRAP_OWNER_CREATED,
            result=AuditResult.SUCCESS,
            actor_user_id=None,
            resource_type="user",
            resource_id=str(user.id),
            detail={"role": RoleName.OWNER.value},
        )
        await db.commit()
    except BootstrapError:
        await db.rollback()
        raise
    except IntegrityError as exc:
        await db.rollback()
        raise BootstrapError("Bootstrap failed due to a data conflict.") from exc
    except AppError as exc:
        await db.rollback()
        raise BootstrapError(str(exc)) from exc
    except Exception:
        await db.rollback()
        raise

    return user
