"""Merge the two Week 7 Alembic heads.

Revision ID: c2f3a6d8b1e4
Revises: a1b2c3d4e5f6, b1c9d4e7f3a2
Create Date: 2026-11-21

The Week 7 settings migration forked the chain from f2a3b4c5d6e7, leaving
a1b2c3d4e5f6 and b1c9d4e7f3a2 as concurrent heads. ``alembic upgrade head``
therefore failed in both Compose profiles. This migration joins the branches;
both branches are schema-compatible, so no data operation is required.
"""

from collections.abc import Sequence

revision: str = "c2f3a6d8b1e4"
down_revision: str | tuple[str, ...] | None = ("a1b2c3d4e5f6", "b1c9d4e7f3a2")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
