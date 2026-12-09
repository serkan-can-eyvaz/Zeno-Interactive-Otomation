"""Stage 1 module contract and registry tests.

No external service or database is involved: these tests pin the isolation
and permission semantics that any future persistent registry must preserve.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.modules import (
    ConnectionType,
    HealthStatus,
    ModuleAlreadyRegisteredError,
    ModuleContractError,
    ModuleDisabledError,
    ModuleHealthReport,
    ModuleManifest,
    ModuleNotRegisteredError,
    ModulePermissionError,
    ModuleRegistry,
    ModuleStatus,
)


def _manifest(**overrides) -> ModuleManifest:
    payload = {
        "module_id": "git-adapter",
        "name": "Git Adapter",
        "version": "1.0.0",
        "core_api_version": "1",
        "connection_type": ConnectionType.REST_API,
        "capabilities": ["git.repository.read", "git.branch.create"],
        "required_permissions": ["git:repo.read"],
        "description": "Example integration used by contract tests.",
    }
    payload.update(overrides)
    return ModuleManifest(**payload)


def test_register_module_with_matching_grants() -> None:
    registry = ModuleRegistry()
    record = registry.register(_manifest(), granted_permissions=["git:repo.read"])

    assert record.status is ModuleStatus.ENABLED
    assert record.health.status is HealthStatus.UNKNOWN
    assert record.granted_permissions == frozenset({"git:repo.read"})
    assert registry.get("git-adapter") is record


def test_module_cannot_grant_itself_permissions() -> None:
    registry = ModuleRegistry()

    with pytest.raises(ModulePermissionError):
        registry.register(_manifest(), granted_permissions=[])

    assert registry.list_records() == []


def test_module_cannot_request_undeclared_grant_after_registration() -> None:
    registry = ModuleRegistry()
    registry.register(
        _manifest(),
        granted_permissions=["git:repo.read", "files:read"],
    )

    assert registry.ensure_permission("git-adapter", "git:repo.read")

    with pytest.raises(ModulePermissionError):
        registry.ensure_permission("git-adapter", "git:repo.write")


def test_duplicate_module_id_is_rejected() -> None:
    registry = ModuleRegistry()
    registry.register(_manifest(), granted_permissions=["git:repo.read"])

    with pytest.raises(ModuleAlreadyRegisteredError):
        registry.register(_manifest(), granted_permissions=["git:repo.read"])


def test_incompatible_core_api_version_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _manifest(core_api_version="2")


def test_invalid_version_and_permission_are_rejected() -> None:
    with pytest.raises(ValidationError):
        _manifest(version="version-one")

    with pytest.raises(ValidationError):
        _manifest(required_permissions=["invalid permission"])

    with pytest.raises(ValidationError):
        _manifest(capabilities=["git.read", "git.read"])


@pytest.mark.parametrize("connection_type", list(ConnectionType))
def test_all_connection_types_share_the_contract(connection_type) -> None:
    registry = ModuleRegistry()
    manifest = _manifest(
        module_id=f"adapter-{connection_type.value}",
        connection_type=connection_type,
        required_permissions=[],
    )
    record = registry.register(manifest, granted_permissions=[])
    assert record.manifest.connection_type is connection_type


def test_disable_and_enable_isolate_module_without_removing_it() -> None:
    registry = ModuleRegistry()
    registry.register(_manifest(), granted_permissions=["git:repo.read"])

    disabled = registry.set_enabled("git-adapter", enabled=False)
    assert disabled.status is ModuleStatus.DISABLED
    with pytest.raises(ModuleDisabledError):
        registry.ensure_permission("git-adapter", "git:repo.read")

    enabled = registry.set_enabled("git-adapter", enabled=True)
    assert enabled.status is ModuleStatus.ENABLED
    assert registry.ensure_permission("git-adapter", "git:repo.read")


def test_unregister_and_unknown_module_errors() -> None:
    registry = ModuleRegistry()
    registry.register(_manifest(), granted_permissions=["git:repo.read"])

    removed = registry.unregister("git-adapter")
    assert removed.manifest.module_id == "git-adapter"

    with pytest.raises(ModuleNotRegisteredError):
        registry.get("git-adapter")
    with pytest.raises(ModuleNotRegisteredError):
        registry.unregister("git-adapter")


def test_health_report_is_recorded() -> None:
    registry = ModuleRegistry()
    registry.register(_manifest(), granted_permissions=["git:repo.read"])

    updated = registry.record_health(
        "git-adapter",
        ModuleHealthReport(
            status=HealthStatus.DEGRADED,
            message="Remote rate limited",
        ),
    )

    assert updated.health.status is HealthStatus.DEGRADED
    assert updated.health.message == "Remote rate limited"
    assert updated.health.checked_at is not None
    assert updated.status is ModuleStatus.ENABLED


def test_invalid_grant_scope_format_is_rejected() -> None:
    registry = ModuleRegistry()
    with pytest.raises(ModuleContractError):
        registry.register(_manifest(), granted_permissions=["git repo read"])
