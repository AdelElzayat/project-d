import argparse
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.event import Event
from app.db.models.minute_aggregate import MinuteAggregate
from app.db.session import get_engine


def minute_start(timestamp: datetime) -> datetime:
    return timestamp.replace(second=0, microsecond=0)


def aggregate_events(
    db: Session, *, since: datetime, until: datetime | None = None
) -> int:
    query = select(Event).where(Event.timestamp >= since)
    if until is not None:
        query = query.where(Event.timestamp < until)

    counts: dict[tuple[str, str, datetime], int] = {}
    for event in db.scalars(query):
        key = (event.camera_id, event.event_type, minute_start(event.timestamp))
        counts[key] = counts.get(key, 0) + 1

    existing = {
        (row.camera_id, row.metric_name, row.bucket_start): row
        for row in db.scalars(select(MinuteAggregate))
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
                )
            )
        else:
            row.value = value
    db.commit()
    return len(counts)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--since", type=datetime.fromisoformat)
    parser.add_argument("--until", type=datetime.fromisoformat)
    args = parser.parse_args()
    since = args.since or datetime.now(timezone.utc) - timedelta(hours=1)
    with Session(get_engine()) as db:
        aggregate_events(db, since=since, until=args.until)


if __name__ == "__main__":
    main()
