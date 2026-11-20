from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "b1c9d4e7f3a2"
down_revision: str | None = "a4e7c1f9b2d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_alerts_day",
        "alerts",
        [text("date(triggered_at)")],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_alerts_day", table_name="alerts")
