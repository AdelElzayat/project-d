from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Event(Base):
    __tablename__ = "legacy_events"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String, nullable=False, index=True)
    payload = Column(JSON, nullable=True)
    received_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at = Column(
        DateTime(timezone=True), nullable=True
    )
    status = Column(
        String, default="pending", nullable=False, index=True
    )
    snapshot_path = Column(String, nullable=True, index=True)

    __table_args__ = (
        Index("ix_events_kind_received_at", "kind", "received_at"),
        Index("ix_events_status_received_at", "status", "received_at"),
    )


class Snapshot(Base):
    __tablename__ = "snapshots"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, nullable=False)
    path = Column(String, nullable=False)
    stored_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_snapshots_event_id", "event_id"),
    )


class RetentionConfig(Base):
    __tablename__ = "legacy_retention_config"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String, nullable=False, unique=True)
    max_days = Column(Integer, nullable=False, default=30)
    is_active = Column(Boolean, default=True, nullable=False)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )