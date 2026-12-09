"""Baseline revision.

Task 01 establishes the migration pipeline. It intentionally introduces no
domain tables; node/agent/task schemas arrive in later tasks.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-09

"""

from collections.abc import Sequence

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """No-op baseline."""


def downgrade() -> None:
    """No-op baseline."""
