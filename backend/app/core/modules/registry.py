"""In-memory module registry contract (Stage 1).

This is the process-local reference implementation of the registry rules. A
persistent, database-backed registry (owned by Zeno Core) is a later-stage
deliverable; the manifest, grant and isolation semantics defined here are the
contract that implementation must preserve.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from threading import RLock
from typing import Iterable

from app.core.modules.contracts import (
    PERMISSION_PATTERN,
    HealthStatus,
    ModuleHealthReport,
    ModuleManifest,
    ModuleStatus,
)


class ModuleContractError(Exception):
    """Base error for module contract violations."""


class ModuleAlreadyRegisteredError(ModuleContractError):
    pass


class ModuleNotRegisteredError(ModuleContractError):
    pass


class ModulePermissionError(ModuleContractError):
    """Raised when a module lacks a required grant or tries to self-grant."""


class ModuleDisabledError(ModuleContractError):
    pass


@dataclass(frozen=True)
class ModuleHealth:
    status: HealthStatus = HealthStatus.UNKNOWN
    message: str | None = None
    checked_at: datetime | None = None


@dataclass(frozen=True)
class ModuleRecord:
    manifest: ModuleManifest
    granted_permissions: frozenset[str]
    status: ModuleStatus = ModuleStatus.ENABLED
    health: ModuleHealth = ModuleHealth()


def _validate_permission_strings(values: Iterable[str]) -> frozenset[str]:
    cleaned = frozenset(str(value).strip() for value in values)
    for value in cleaned:
        if not PERMISSION_PATTERN.match(value):
            raise ModuleContractError(
                f"Invalid permission scope: {value!r}. "
                "Expected 'namespace:action'."
            )
    return cleaned


class ModuleRegistry:
    """Registry enforcing module isolation and grant boundaries.

    Semantics:

    - ``module_id`` is unique while registered.
    - A module may only request scopes that the operator explicitly grants at
      registration time; missing grants abort registration.
    - Grants are immutable for the lifetime of a registration. There is no
      API that lets a module add a grant to itself.
    - Disabling or unregistering a module never touches core state; the core
      continues to run without it.
    """

    def __init__(self) -> None:
        self._records: dict[str, ModuleRecord] = {}
        self._lock = RLock()

    def register(
        self,
        manifest: ModuleManifest,
        *,
        granted_permissions: Iterable[str],
    ) -> ModuleRecord:
        granted = _validate_permission_strings(granted_permissions)
        missing = manifest.required_permission_set - granted
        if missing:
            raise ModulePermissionError(
                "Module cannot grant itself permissions. Missing grants: "
                + ", ".join(sorted(missing))
            )

        with self._lock:
            if manifest.module_id in self._records:
                raise ModuleAlreadyRegisteredError(
                    f"Module '{manifest.module_id}' is already registered."
                )
            record = ModuleRecord(
                manifest=manifest,
                granted_permissions=granted,
            )
            self._records[manifest.module_id] = record
            return record

    def unregister(self, module_id: str) -> ModuleRecord:
        with self._lock:
            record = self._records.pop(module_id, None)
        if record is None:
            raise ModuleNotRegisteredError(
                f"Module '{module_id}' is not registered."
            )
        return record

    def get(self, module_id: str) -> ModuleRecord:
        with self._lock:
            record = self._records.get(module_id)
        if record is None:
            raise ModuleNotRegisteredError(
                f"Module '{module_id}' is not registered."
            )
        return record

    def list_records(self) -> list[ModuleRecord]:
        with self._lock:
            records = list(self._records.values())
        return sorted(records, key=lambda record: record.manifest.module_id)

    def set_enabled(self, module_id: str, *, enabled: bool) -> ModuleRecord:
        with self._lock:
            record = self._records.get(module_id)
            if record is None:
                raise ModuleNotRegisteredError(
                    f"Module '{module_id}' is not registered."
                )
            updated = replace(
                record,
                status=ModuleStatus.ENABLED if enabled else ModuleStatus.DISABLED,
            )
            self._records[module_id] = updated
            return updated

    def record_health(
        self, module_id: str, report: ModuleHealthReport
    ) -> ModuleRecord:
        with self._lock:
            record = self._records.get(module_id)
            if record is None:
                raise ModuleNotRegisteredError(
                    f"Module '{module_id}' is not registered."
                )
            updated = replace(
                record,
                health=ModuleHealth(
                    status=report.status,
                    message=report.message,
                    checked_at=datetime.now(timezone.utc),
                ),
            )
            self._records[module_id] = updated
            return updated

    def ensure_permission(
        self, module_id: str, permission: str
    ) -> ModuleRecord:
        """Authorize a module action against its explicit grants.

        Every module-originated operation must pass through this boundary
        (or an equivalent persistent, centralized check) before touching
        core data.
        """
        record = self.get(module_id)
        if record.status is not ModuleStatus.ENABLED:
            raise ModuleDisabledError(f"Module '{module_id}' is disabled.")
        if permission not in record.granted_permissions:
            raise ModulePermissionError(
                f"Module '{module_id}' does not hold scope '{permission}'."
            )
        return record
