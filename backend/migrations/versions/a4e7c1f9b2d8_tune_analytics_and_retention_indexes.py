from collections.abc import Sequence

from alembic import op

revision: str = "a4e7c1f9b2d8"
down_revision: str | None = "f2a3b4c5d6e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_events_camera_timestamp", "events", ["camera_id", "timestamp"])
    op.create_index(
        "ix_events_event_type_timestamp", "events", ["event_type", "timestamp"]
    )
    op.create_index("ix_events_zone_timestamp", "events", ["zone_id", "timestamp"])
    op.create_index("ix_events_class_timestamp", "events", ["class_id", "timestamp"])
    op.create_index("ix_alerts_triggered_at", "alerts", ["triggered_at"])
    op.create_index(
        "ix_alerts_camera_triggered_at", "alerts", ["camera_id", "triggered_at"]
    )
    op.create_index("ix_snapshot_paths_created_at", "snapshot_paths", ["created_at"])
    op.create_index(
        "ix_minute_aggregates_metric_bucket",
        "minute_aggregates",
        ["metric_name", "bucket_start"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_minute_aggregates_metric_bucket", table_name="minute_aggregates"
    )
    op.drop_index("ix_snapshot_paths_created_at", table_name="snapshot_paths")
    op.drop_index("ix_alerts_camera_triggered_at", table_name="alerts")
    op.drop_index("ix_alerts_triggered_at", table_name="alerts")
    op.drop_index("ix_events_class_timestamp", table_name="events")
    op.drop_index("ix_events_zone_timestamp", table_name="events")
    op.drop_index("ix_events_event_type_timestamp", table_name="events")
    op.drop_index("ix_events_camera_timestamp", table_name="events")
