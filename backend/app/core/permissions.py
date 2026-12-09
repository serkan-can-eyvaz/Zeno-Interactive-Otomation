"""Central role-based access control (RBAC) definitions.

Permissions are defined once here and granted to roles through a single
matrix. Endpoints ask the authorization layer for a permission instead of
hardcoding role checks. Resource-scoped permissions can be added later without
changing the endpoint contract.
"""

from __future__ import annotations

from enum import Enum

from app.core.enums import RoleName


class Permission(str, Enum):
    USERS_VIEW = "users:view"
    USERS_CREATE = "users:create"
    USERS_UPDATE = "users:update"
    USERS_DEACTIVATE = "users:deactivate"
    USERS_MANAGE_ROLE = "users:manage_role"
    USERS_REVOKE_SESSIONS = "users:revoke_sessions"
    TEAMS_VIEW = "teams:view"
    TEAMS_MANAGE = "teams:manage"
    TEAM_MEMBERS_VIEW = "team_members:view"
    TEAM_MEMBERS_MANAGE = "team_members:manage"
    AUDIT_VIEW = "audit:view"


ALL_PERMISSIONS: frozenset[Permission] = frozenset(Permission)

ROLE_PERMISSIONS: dict[RoleName, frozenset[Permission]] = {
    RoleName.OWNER: ALL_PERMISSIONS,
    RoleName.ADMIN: frozenset(
        {
            Permission.USERS_VIEW,
            Permission.USERS_CREATE,
            Permission.USERS_UPDATE,
            Permission.USERS_DEACTIVATE,
            Permission.USERS_MANAGE_ROLE,
            Permission.USERS_REVOKE_SESSIONS,
            Permission.TEAMS_VIEW,
            Permission.TEAMS_MANAGE,
            Permission.TEAM_MEMBERS_VIEW,
            Permission.TEAM_MEMBERS_MANAGE,
            Permission.AUDIT_VIEW,
        }
    ),
    # Members can browse the organization but cannot modify it.
    RoleName.MEMBER: frozenset(
        {
            Permission.USERS_VIEW,
            Permission.TEAMS_VIEW,
            Permission.TEAM_MEMBERS_VIEW,
        }
    ),
    # Viewers see team structure only.
    RoleName.VIEWER: frozenset(
        {
            Permission.TEAMS_VIEW,
            Permission.TEAM_MEMBERS_VIEW,
        }
    ),
}


def permissions_for_role(role_name: str | RoleName) -> frozenset[Permission]:
    """Return the permission set for a role, or an empty set if unknown."""
    try:
        role = RoleName(role_name)
    except ValueError:
        return frozenset()
    return ROLE_PERMISSIONS.get(role, frozenset())


def role_has_permission(role_name: str | RoleName, permission: Permission) -> bool:
    return permission in permissions_for_role(role_name)
