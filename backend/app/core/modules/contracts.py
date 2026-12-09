"""Module manifest and adapter contracts.

Design goals:

- Modules are replaceable integrations, not the brain of Zeno.
- A manifest is declarative and versioned against the Zeno Core API.
- Modules declare the scopes they need; operators grant a subset/superset.
  A module can never grant itself anything.
- Connection transports are an enum today so REST, MCP, webhooks and future
  node/worker adapters share one contract without rewriting the core.
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator

CORE_API_VERSION = "1"

MODULE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_.-]{2,63}$")
SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
CAPABILITY_PATTERN = re.compile(r"^[a-z][a-z0-9_.:-]{1,95}$")
PERMISSION_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,31}:[a-z][a-z0-9_.-]{1,47}$")


class ConnectionType(str, Enum):
    """Transport used to reach a module.

    All values are defined in Stage 1; only their contracts are implemented.
    """

    REST_API = "rest_api"
    MCP = "mcp"
    WEBHOOK = "webhook"
    NODE_WORKER = "node_worker"
    EXTERNAL_SERVICE = "external_service"


class ModuleStatus(str, Enum):
    DISABLED = "disabled"
    ENABLED = "enabled"


class HealthStatus(str, Enum):
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


class ModuleManifest(BaseModel):
    """Declarative description of an integration module."""

    model_config = ConfigDict(extra="forbid")

    module_id: str = Field(
        description="Stable, URL-safe identifier (e.g. 'git-adapter').",
    )
    name: str = Field(min_length=1, max_length=100)
    version: str = Field(description="Semantic version of the module.")
    core_api_version: str = Field(
        default=CORE_API_VERSION,
        description="Zeno Core contract version this module targets.",
    )
    connection_type: ConnectionType
    capabilities: list[str] = Field(
        default_factory=list,
        description="Capabilities the module provides to Zeno.",
    )
    required_permissions: list[str] = Field(
        default_factory=list,
        description="Integration scopes the module needs, e.g. 'git:repo.read'.",
    )
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("module_id")
    @classmethod
    def _validate_module_id(cls, value: str) -> str:
        value = value.strip().lower()
        if not MODULE_ID_PATTERN.match(value):
            raise ValueError(
                "module_id must start with a letter and contain only "
                "lowercase letters, digits, dots, underscores or hyphens."
            )
        return value

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name cannot be empty.")
        return cleaned

    @field_validator("version")
    @classmethod
    def _validate_version(cls, value: str) -> str:
        if not SEMVER_PATTERN.match(value.strip()):
            raise ValueError("version must be a semantic version (e.g. 1.2.0).")
        return value.strip()

    @field_validator("core_api_version")
    @classmethod
    def _validate_core_api_version(cls, value: str) -> str:
        if value != CORE_API_VERSION:
            raise ValueError(
                f"Unsupported core_api_version '{value}'. "
                f"Zeno Core accepts '{CORE_API_VERSION}'."
            )
        return value

    @field_validator("capabilities")
    @classmethod
    def _validate_capabilities(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        for value in cleaned:
            if not CAPABILITY_PATTERN.match(value):
                raise ValueError(f"Invalid capability name: {value!r}.")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("capabilities must be unique.")
        return cleaned

    @field_validator("required_permissions")
    @classmethod
    def _validate_permissions(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        for value in cleaned:
            if not PERMISSION_PATTERN.match(value):
                raise ValueError(
                    "required_permissions must use 'namespace:action' format, "
                    f"got {value!r}."
                )
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("required_permissions must be unique.")
        return cleaned

    @property
    def required_permission_set(self) -> frozenset[str]:
        return frozenset(self.required_permissions)


class ModuleHealthReport(BaseModel):
    """Result of an adapter health check."""

    model_config = ConfigDict(extra="forbid")

    status: HealthStatus
    message: str | None = Field(default=None, max_length=500)


@runtime_checkable
class ModuleAdapter(Protocol):
    """Lifecycle contract for a module adapter.

    Adapters are expected to live outside Zeno's core process in later stages.
    They must never be given direct database access; all state changes go
    through Zeno's API and are subject to central RBAC and approval policy.
    """

    manifest: ModuleManifest

    async def check_health(self) -> ModuleHealthReport:
        """Return the current health of the module."""

    async def close(self) -> None:
        """Release transport resources. Called when Zeno disables the module."""
