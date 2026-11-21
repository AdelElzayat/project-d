"""Add per-camera worker options.

Revision ID: d3a4b7e9c2f5
Revises: c2f3a6d8b1e4
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d3a4b7e9c2f5"
down_revision: str | None = "c2f3a6d8b1e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "cameras",
        sa.Column("worker_options", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("cameras", "worker_options")
