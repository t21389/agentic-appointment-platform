"""Milestone 1 baseline migration

Revision ID: 0001mockehr
Revises:
Create Date: 2026-12-25
"""

revision: str = "0001mockehr"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Apply Milestone 1 baseline; no domain resources are persisted yet."""


def downgrade() -> None:
    """Revert Milestone 1 baseline."""
