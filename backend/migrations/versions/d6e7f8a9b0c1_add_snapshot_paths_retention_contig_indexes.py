"""add snapshot_paths and retention_contig tables, add indexes

Revision ID: d6e7f8a9b0c1
Revises: c5d7e9f2a4b6
Create Date: 2026-10-23 00:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d6e7f8a9b0c1"
down_revision: str | None = "c5d7e9f2a4b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "snapshot_paths",
        sa.Column("snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("camera_id", sa.String(length=128), nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=True),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("frame_number", sa.Integer(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["camera_id"], ["cameras.camera_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["event_id"], ["events.event_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("snapshot_id"),
    )
    op.create_table(
        "retention_contig",
        sa.Column("contig_id", sa.String(length=36), nullable=False),
        sa.Column("camera_id", sa.String(length=128), nullable=False),
        sa.Column("start_event_id", sa.String(length=64), nullable=True),
        sa.Column("end_event_id", sa.String(length=64), nullable=True),
        sa.Column("start_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["camera_id"], ["cameras.camera_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["start_event_id"], ["events.event_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["end_event_id"], ["events.event_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("contig_id"),
    )
    op.create_index("ix_events_camera_id", "events", ["camera_id"])
    op.create_index("ix_events_timestamp", "events", ["timestamp"])
    op.create_index("ix_events_event_type", "events", ["event_type"])
    op.create_index("ix_snapshot_paths_camera_id", "snapshot_paths", ["camera_id"])
    op.create_index("ix_snapshot_paths_event_id", "snapshot_paths", ["event_id"])
    op.create_index(
        "ix_retention_contig_camera_id", "retention_contig", ["camera_id"]
    )
    op.create_index(
        "ix_retention_contig_start_timestamp",
        "retention_contig",
        ["start_timestamp"],
    )


def downgrade() -> None:
    op.drop_index("ix_retention_contig_start_timestamp", table_name="retention_contig")
    op.drop_index("ix_retention_contig_camera_id", table_name="retention_contig")
    op.drop_index("ix_snapshot_paths_event_id", table_name="snapshot_paths")
    op.drop_index("ix_snapshot_paths_camera_id", table_name="snapshot_paths")
    op.drop_index("ix_events_event_type", table_name="events")
    op.drop_index("ix_events_timestamp", table_name="events")
    op.drop_index("ix_events_camera_id", table_name="events")
    op.drop_table("retention_contig")
    op.drop_table("snapshot_paths")
