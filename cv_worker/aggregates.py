from datetime import datetime, timezone

from contracts.analytics import AnalyticsResult

VEHICLE_CLASSES = (1, 2, 3, 5, 7)


def _minute_bucket() -> datetime:
    return datetime.now(timezone.utc).replace(second=0, microsecond=0)


def _metric_name(value: str) -> str:
    return value[:64]


class MinuteAggregator:
    def __init__(self, camera_id: str) -> None:
        self.camera_id = camera_id
        self._bucket = _minute_bucket()
        self._values: dict[str, int] = {}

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
            self._values = {}
            self._bucket = bucket

        counts = analytics.current_counts
        self._values["person_count"] = counts.get(0, 0)
        self._values["vehicle_count"] = sum(
            counts.get(class_id, 0) for class_id in VEHICLE_CLASSES
        )
        self._values["track_count"] = sum(counts.values())
        for class_id, count in counts.items():
            self._values[f"class_{class_id}_count"] = count
        for zone_id, zone_counts in analytics.zone_counts.items():
            for class_id, count in zone_counts.items():
                self._values[f"zone_{zone_id}_class_{class_id}_count"] = count
        self._values["event_count"] = self._values.get("event_count", 0) + event_count
        return ready

    def flush(self) -> list[dict[str, object]]:
        payloads = self._payloads(self._bucket)
        self._values = {}
        return payloads

    def _payloads(self, bucket: datetime) -> list[dict[str, object]]:
        return [
            {
                "camera_id": self.camera_id,
                "metric_name": _metric_name(name),
                "bucket_start": bucket.isoformat(),
                "value": value,
                "granularity": "minute",
            }
            for name, value in sorted(self._values.items())
        ]
