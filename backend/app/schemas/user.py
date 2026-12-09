"""User request/response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.enums import RoleName
from app.core.security import normalize_username, validate_password_strength


def _clean_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Name fields cannot be empty.")
    return cleaned


def _normalise_email(value: str) -> str:
    return value.strip().lower()


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    username: str = Field(min_length=3, max_length=32)
    email: EmailStr
    password: str
    role: RoleName = RoleName.MEMBER

    @field_validator("first_name", "last_name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _clean_name(value)

    @field_validator("username")
    @classmethod
    def _validate_username(cls, value: str) -> str:
        return normalize_username(value)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: EmailStr) -> str:
        return _normalise_email(str(value))

    @field_validator("password")
    @classmethod
    def _validate_password(cls, value: str) -> str:
        return validate_password_strength(value)


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    role: RoleName | None = None

    @field_validator("first_name", "last_name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        return None if value is None else _clean_name(value)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: EmailStr | None) -> str | None:
        return None if value is None else _normalise_email(str(value))


class UserResponse(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    username: str
    email: str
    role: str
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_user(cls, user: object) -> "UserResponse":
        # Attributes are loaded explicitly; role is eagerly loaded.
        return cls(
            id=user.id,  # type: ignore[attr-defined]
            first_name=user.first_name,  # type: ignore[attr-defined]
            last_name=user.last_name,  # type: ignore[attr-defined]
            username=user.username,  # type: ignore[attr-defined]
            email=user.email,  # type: ignore[attr-defined]
            role=user.role.name,  # type: ignore[attr-defined]
            is_active=user.is_active,  # type: ignore[attr-defined]
            last_login_at=user.last_login_at,  # type: ignore[attr-defined]
            created_at=user.created_at,  # type: ignore[attr-defined]
            updated_at=user.updated_at,  # type: ignore[attr-defined]
        )


class UserSummary(BaseModel):
    id: uuid.UUID
    username: str
    first_name: str
    last_name: str
    role: str
    is_active: bool

    @classmethod
    def from_user(cls, user: object) -> "UserSummary":
        return cls(
            id=user.id,  # type: ignore[attr-defined]
            username=user.username,  # type: ignore[attr-defined]
            first_name=user.first_name,  # type: ignore[attr-defined]
            last_name=user.last_name,  # type: ignore[attr-defined]
            role=user.role.name,  # type: ignore[attr-defined]
            is_active=user.is_active,  # type: ignore[attr-defined]
        )


class PaginatedUsers(BaseModel):
    items: list[UserResponse]
    total: int
    limit: int
    offset: int
