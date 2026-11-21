import argparse
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.db.models.event import Event
from app.db.models.minute_aggregate import MinuteAggregate
from app.db.session import get_engine
from contracts.zone_events import EventType

logger = logging.getLogger(__name__)

EVENT_METRIC_NAMES = {event_type.value for event_type in EventType}

MAX_ATTEMPTS = 3
# Serializes in-process jobs; the unique aggregate constraint handles races
# between separate backend/worker processes.
_AGGREGATION_LOCK = threading.Lock()


def minute_start(timestamp: datetime) -> datetime:
    return timestamp.replace(second=0, microsecond=0)


def _ensure_timezone(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _complete_bucket_until(until: datetime) -> datetime:
    """Return the exclusive end of the last complete minute before ``until``."""
    return minute_start(until)


def _upsert_statement(db: Session, values: dict) -> object:
    """Build a portable INSERT ... ON CONFLICT DO UPDATE statement."""
    dialect = db.get_bind().dialect.name
    insert_fn = postgresql_insert if dialect == "postgresql" else sqlite_insert
    statement = insert_fn(MinuteAggregate).values(**values)
    return statement.on_conflict_do_update(
        index_elements=[
            MinuteAggregate.camera_id,
            MinuteAggregate.metric_name,
            MinuteAggregate.bucket_start,
            MinuteAggregate.granularity,
        ],
        set_={"value": statement.excluded.value},
    )


def _aggregate_once(
    db: Session, *, since: datetime, until: datetime | None
) -> int:
    # Recompute complete minute buckets so a job starting off-minute cannot
    # overwrite a bucket with a partial count.
    query_start = minute_start(since)
    query_until = _complete_bucket_until(until) if until is not None else None

    query = select(Event.camera_id, Event.event_type, Event.timestamp).where(
        Event.timestamp >= query_start
    )
    if query_until is not None:
        query = query.where(Event.timestamp < query_until)

    counts: dict[tuple[str, str, datetime], int] = {}
    for camera_id, event_type, timestamp in db.execute(query):
        bucket = minute_start(timestamp)
        key = (camera_id, event_type, bucket)
        counts[key] = counts.get(key, 0) + 1

    if not counts:
        logger.info("aggregation_complete buckets=0 since=%s until=%s", since, until)
        return 0

    buckets = {bucket for _, _, bucket in counts}
    bucket_min, bucket_max = min(buckets), max(buckets)
    camera_ids = {camera_id for camera_id, _, _ in counts}

    existing_query = select(MinuteAggregate).where(
        MinuteAggregate.bucket_start >= bucket_min,
        MinuteAggregate.bucket_start <= bucket_max,
        MinuteAggregate.granularity == "minute",
        MinuteAggregate.camera_id.in_(camera_ids),
    )
    existing = {
        (row.camera_id, row.metric_name, row.bucket_start): row
        for row in db.scalars(existing_query)
    }

    for (camera_id, metric_name, bucket), value in counts.items():
        db.execute(
            _upsert_statement(
                db,
                {
                    "camera_id": camera_id,
                    "metric_name": metric_name,
                    "bucket_start": bucket,
                    "value": value,
                    "granularity": "minute",
                }
            )
        )

    # Remove aggregate rows that no longer have matching events. Scope the
    # cleanup to the recomputed cameras/metrics so unrelated worker metrics
    # posted to /aggregates are preserved.
    stale_keys = [
        key
        for key in existing
        if key not in counts and key[1] in EVENT_METRIC_NAMES
    ]
    if stale_keys:
        stale_conditions = [
            and_(
                MinuteAggregate.camera_id == camera_id,
                MinuteAggregate.metric_name == metric_name,
                MinuteAggregate.bucket_start == bucket,
                MinuteAggregate.granularity == "minute",
            )
            for camera_id, metric_name, bucket in stale_keys
        ]
        db.execute(delete(MinuteAggregate).where(or_(*stale_conditions)))

    db.commit()
    logger.info(
        "aggregation_complete buckets=%s since=%s until=%s",
        len(counts),
        since,
        until,
    )
    return len(counts)


def aggregate_events(
    db: Session,
    *,
    since: datetime,
    until: datetime | None = None,
    max_attempts: int = MAX_ATTEMPTS,
) -> int:
    """Aggregate events into minute buckets with retry and rollback safety."""
    since = _ensure_timezone(since)
    until = _ensure_timezone(until) if until is not None else None
    with _AGGREGATION_LOCK:
        for attempt in range(1, max_attempts + 1):
            try:
                return _aggregate_once(db, since=since, until=until)
            except (OperationalError, IntegrityError) as exc:
                db.rollback()
                if attempt == max_attempts:
                    logger.error("aggregation_failed attempts=%s error=%s", attempt, exc)
                    raise
                logger.warning(
                    "aggregation_retry attempt=%s error=%s", attempt, exc
                )
                time.sleep(0.05 * attempt)


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate event records into minute buckets.")
    parser.add_argument("--since", type=datetime.fromisoformat)
    parser.add_argument("--until", type=datetime.fromisoformat)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    since = args.since or datetime.now(timezone.utc) - timedelta(hours=1)
    try:
        with Session(get_engine()) as db:
            updated = aggregate_events(db, since=since, until=args.until)
    except Exception:
        logger.exception("aggregation_job_failed")
        raise SystemExit(1) from None
    logger.info("aggregation_job_finished updated_buckets=%s", updated)


if __name__ == "__main__":
    main()
