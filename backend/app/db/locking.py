"""PostgreSQL transaction-level locks.

The last-owner invariant is a cross-row invariant, so it cannot be enforced by
a unique constraint. Owner-governance mutations therefore take a
transaction-level advisory lock (``pg_advisory_xact_lock``) before reading the
owner count. The lock is released automatically when the transaction commits
or rolls back.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Application-wide constant. Must stay stable across processes/instances.
OWNER_GOVERNANCE_LOCK_KEY = 0x5A454E4F  # "ZENO"


async def acquire_owner_governance_lock(db: AsyncSession) -> None:
    """Serialize operations that can change the set of active owners.

    Acquires a PostgreSQL transaction-scoped advisory lock. The caller must
    keep using the same session/transaction until commit or rollback.
    """
    await db.execute(
        text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"),
        {"key": OWNER_GOVERNANCE_LOCK_KEY},
    )
