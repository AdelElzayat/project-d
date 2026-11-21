from datetime import datetime, timezone
from hashlib import sha256

from contracts.analytics import AnalyticsResult
from contracts.zone_events import EventType

VEHICLE_CLASSES = (1, 2, 3, 5, 7)
METRIC_NAME_MAX_LENGTH = 64
_HASH_LENGTH = 8


def _minute_bucket() -> datetime:
    return datetime.now(timezone.utc).replace(second=0, microsecond=0)


def _metric_name(value: str) -> str:
    """Keep short names intact; append a stable hash when truncation is needed."""

    if len(value) <= METRIC_NAME_MAX_LENGTH:
        return value
    digest = sha256(value.encode("utf-8")).hexdigest()[:_HASH_LENGTH]
    prefix_length = METRIC_NAME_MAX_LENGTH - _HASH_LENGTH - 1
    return f"{value[:prefix_length]}~{digest}"


def _summarize(name: str, samples: list[int]) -> int:
    """Reduce one minute's samples to the value reported for a metric."""
    if name == "event_count" or name.endswith(("_entries", "_exits")):
        return sum(samples)
    return round(sum(samples) / len(samples))


class MinuteAggregator:
    def __init__(self, camera_id: str) -> None:
        self.camera_id = camera_id
        self._bucket = _minute_bucket()
        self._samples: dict[str, list[int]] = {}

    def _add(self, name: str, value: int) -> None:
        self._samples.setdefault(name, []).append(int(value))

    def update(
        self,
        analytics: AnalyticsResult,
        *,
        event_count: int = 0,
    ) -> list[dict[str, object]]:
        bucket = _minute_bucket()
        ready: list[dict[str, object]] = []
        if bucket != self._bucket:
            ready = self._payloads(self._bucket)
            self._samples = {}
            self._bucket = bucket

        counts = analytics.current_counts
        self._add("person_count", counts.get(0, 0))
        self._add(
            "vehicle_count",
            sum(counts.get(class_id, 0) for class_id in VEHICLE_CLASSES),
        )
        self._add("track_count", sum(counts.values()))
        for class_id, count in counts.items():
            self._add(f"class_{class_id}_count", count)
        for zone_id, zone_counts in analytics.zone_counts.items():
            for class_id, count in zone_counts.items():
                self._add(f"zone_{zone_id}_class_{class_id}_count", count)
        entry_counts: dict[str, int] = {}
        exit_counts: dict[str, int] = {}
        for event in analytics.events:
            zone_id = event.payload.zone_id
            if not zone_id:
                continue
            if event.payload.event_type == EventType.ENTERED_ZONE:
                entry_counts[zone_id] = entry_counts.get(zone_id, 0) + 1
            elif event.payload.event_type == EventType.EXITED_ZONE:
                exit_counts[zone_id] = exit_counts.get(zone_id, 0) + 1
        for zone_id, count in entry_counts.items():
            self._add(f"zone_{zone_id}_entries", count)
        for zone_id, count in exit_counts.items():
            self._add(f"zone_{zone_id}_exits", count)
        self._add("event_count", event_count)
        return ready

    def flush(self) -> list[dict[str, object]]:
        payloads = self._payloads(self._bucket)
        self._samples = {}
        return payloads

    def _payloads(self, bucket: datetime) -> list[dict[str, object]]:
        return [
            {
                "camera_id": self.camera_id,
                "metric_name": _metric_name(name),
                "bucket_start": bucket.isoformat(),
                "value": _summarize(name, samples),
                "granularity": "minute",
            }
            for name, samples in sorted(self._samples.items())
        ]
