import argparse
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.event import Event
from app.db.models.minute_aggregate import MinuteAggregate
from app.db.session import get_engine

logger = logging.getLogger(__name__)


def minute_start(timestamp: datetime) -> datetime:
    return timestamp.replace(second=0, microsecond=0)


def _ensure_timezone(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def aggregate_events(
    db: Session, *, since: datetime, until: datetime | None = None
) -> int:
    since = _ensure_timezone(since)
    until = _ensure_timezone(until) if until is not None else None

    query = select(Event.camera_id, Event.event_type, Event.timestamp).where(
        Event.timestamp >= since
    )
    if until is not None:
        query = query.where(Event.timestamp < until)

    counts: dict[tuple[str, str, datetime], int] = {}
    for camera_id, event_type, timestamp in db.execute(query):
        bucket = minute_start(timestamp)
        key = (camera_id, event_type, bucket)
        counts[key] = counts.get(key, 0) + 1

    if not counts:
        logger.info("aggregation_complete buckets=0 since=%s until=%s", since, until)
        return 0

    buckets = {bucket for _, _, bucket in counts}
    bucket_min = min(buckets)
    bucket_max = max(buckets)
    camera_ids = {camera_id for camera_id, _, _ in counts}
    metric_names = {metric_name for _, metric_name, _ in counts}

    existing_query = select(MinuteAggregate).where(
        MinuteAggregate.bucket_start >= bucket_min,
        MinuteAggregate.bucket_start <= bucket_max,
        MinuteAggregate.granularity == "minute",
        MinuteAggregate.camera_id.in_(camera_ids),
        MinuteAggregate.metric_name.in_(metric_names),
    )
    existing = {
        (row.camera_id, row.metric_name, row.bucket_start): row
        for row in db.scalars(existing_query)
    }

    for (camera_id, metric_name, bucket), value in counts.items():
        row = existing.get((camera_id, metric_name, bucket))
        if row is None:
            db.add(
                MinuteAggregate(
                    camera_id=camera_id,
                    metric_name=metric_name,
                    bucket_start=bucket,
                    value=value,
                    granularity="minute",
                )
            )
        else:
            row.value = value

    db.commit()
    logger.info(
        "aggregation_complete buckets=%s since=%s until=%s",
        len(counts),
        since,
        until,
    )
    return len(counts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate event records into minute buckets.")
    parser.add_argument("--since", type=datetime.fromisoformat)
    parser.add_argument("--until", type=datetime.fromisoformat)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    since = args.since or datetime.now(timezone.utc) - timedelta(hours=1)
    with Session(get_engine()) as db:
        updated = aggregate_events(db, since=since, until=args.until)
    logger.info("aggregation_job_finished updated_buckets=%s", updated)


if __name__ == "__main__":
    main()
