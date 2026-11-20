from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2a3b4c5d6e7"
down_revision: str | None = "e7f8a9b0c1d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rule_config",
        sa.Column("config_id", sa.String(length=36), nullable=False),
        sa.Column("camera_id", sa.String(length=128), nullable=False),
        sa.Column("zone_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("rule_type", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("threshold", sa.Float(), nullable=True),
        sa.Column("cooldown_ms", sa.Integer(), nullable=True),
        sa.Column("severity", sa.String(length=32), nullable=False, server_default="warning"),
        sa.Column("metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("config_id"),
    )
    op.create_table(
        "minute_aggregates",
        sa.Column("aggregate_id", sa.String(length=36), nullable=False),
        sa.Column("camera_id", sa.String(length=128), nullable=False),
        sa.Column("metric_name", sa.String(length=64), nullable=False),
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("granularity", sa.String(length=16), nullable=False, server_default="minute"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("aggregate_id"),
        sa.UniqueConstraint(
            "camera_id",
            "metric_name",
            "bucket_start",
            "granularity",
            name="uq_minute_aggregates_bucket",
        ),
    )
    op.create_index("ix_rule_config_camera_id", "rule_config", ["camera_id"])
    op.create_index("ix_minute_aggregates_camera_id", "minute_aggregates", ["camera_id"])
    op.create_index("ix_minute_aggregates_bucket_start", "minute_aggregates", ["bucket_start"])


def downgrade() -> None:
    op.drop_index("ix_minute_aggregates_bucket_start", table_name="minute_aggregates")
    op.drop_index("ix_minute_aggregates_camera_id", table_name="minute_aggregates")
    op.drop_index("ix_rule_config_camera_id", table_name="rule_config")
    op.drop_table("minute_aggregates")
    op.drop_table("rule_config")
