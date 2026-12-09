"""Shared enumerations for the user, team and audit domains."""

from enum import Enum


class RoleName(str, Enum):
    """System-wide role names.

    The values match the seeded ``roles.name`` rows. Keeping them in one place
    allows the permission matrix and the API schemas to stay in sync.
    """

    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class TeamRole(str, Enum):
    """Role of a user within a single team.

    Team roles describe collaboration structure only; they do not grant
    system-wide permissions. System access is controlled by ``RoleName``.
    """

    LEAD = "lead"
    MEMBER = "member"
    VIEWER = "viewer"


class MembershipStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class AuditEventType(str, Enum):
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGOUT = "logout"
    USER_CREATED = "user_created"
    USER_UPDATED = "user_updated"
    USER_DEACTIVATED = "user_deactivated"
    USER_ACTIVATED = "user_activated"
    ROLE_CHANGED = "role_changed"
    TEAM_MEMBERSHIP_CHANGED = "team_membership_changed"
    TEAM_CREATED = "team_created"
    PASSWORD_CHANGED = "password_changed"
    SESSION_REVOKED = "session_revoked"
    BOOTSTRAP_OWNER_CREATED = "bootstrap_owner_created"


class AuditResult(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
