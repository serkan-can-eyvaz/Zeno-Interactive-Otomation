"""Zeno Core module contract and registry foundation (Stage 1).

External tools integrate with Zeno through adapters implementing these
contracts. They never own Zeno's central data, RBAC or approval decisions.
"""

from app.core.modules.contracts import (
    CORE_API_VERSION,
    ConnectionType,
    HealthStatus,
    ModuleAdapter,
    ModuleHealthReport,
    ModuleManifest,
    ModuleStatus,
)
from app.core.modules.registry import (
    ModuleAlreadyRegisteredError,
    ModuleContractError,
    ModuleDisabledError,
    ModuleHealth,
    ModulePermissionError,
    ModuleRecord,
    ModuleRegistry,
    ModuleNotRegisteredError,
)

__all__ = [
    "CORE_API_VERSION",
    "ConnectionType",
    "HealthStatus",
    "ModuleAdapter",
    "ModuleAlreadyRegisteredError",
    "ModuleContractError",
    "ModuleDisabledError",
    "ModuleHealth",
    "ModuleHealthReport",
    "ModuleManifest",
    "ModuleNotRegisteredError",
    "ModulePermissionError",
    "ModuleRecord",
    "ModuleRegistry",
    "ModuleStatus",
]
