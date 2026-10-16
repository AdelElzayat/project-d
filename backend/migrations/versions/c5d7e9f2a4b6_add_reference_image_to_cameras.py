"""add reference_image to cameras

Revision ID: c5d7e9f2a4b6
Revises: b8e2d4c6f1a3
Create Date: 2026-10-16 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5d7e9f2a4b6"
down_revision: str | None = "b8e2d4c6f1a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("cameras") as batch_op:
        batch_op.add_column(
            sa.Column("reference_image", sa.String(length=1024), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("cameras") as batch_op:
        batch_op.drop_column("reference_image")
