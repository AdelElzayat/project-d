"""Publish worker tracks, counts, and events to Redis."""

import json
from collections.abc import Sequence
from datetime import datetime, timezone

from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from contracts.analytics import AnalyticsResult
from contracts.tracking import FrameResult
from contracts.zone_events import Alert

HEARTBEAT_TTL_SECONDS = 15


def heartbeat_key(camera_id: str) -> str:
    return f"worker:heartbeat:{camera_id}"


def build_tracking_message(result: FrameResult) -> dict[str, object]:
    """Wrap the original FrameResult in a message for the backend."""
    if not result.camera_id.strip():
        raise ValueError("FrameResult must have a nonempty camera_id.")

    return {
        "type": "tracks",
        "camera_id": result.camera_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": result.model_dump(mode="json"),
    }


class RedisPublisher:
    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        channel: str = "camera:stream",
    ) -> None:
        self.channel = channel
        self._client = Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
            retry=Retry(NoBackoff(), 0),
        )

    def ping(self) -> bool:
        """Check whether Redis is reachable."""
        return bool(self._client.ping())

    def publish(self, result: FrameResult) -> int:
        """Publish a tracking frame and return the subscriber count."""
        message = build_tracking_message(result)
        encoded_message = json.dumps(message, allow_nan=False)
        return self._client.publish(self.channel, encoded_message)

    def publish_frame(
        self,
        result: FrameResult,
        analytics: AnalyticsResult,
        *,
        alerts: Sequence[Alert] = (),
    ) -> None:
        """Publish one frame's tracks, counts, and analytics events."""
        current = analytics.current_counts
        vehicle_classes = (1, 2, 3, 5, 7)

        counts_message = {
            "type": "counts",
            "camera_id": result.camera_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": {
                "frame_id": result.frame_id,
                "current_counts": current,
                "total_unique_counts": analytics.total_unique_counts,
                "zone_counts": analytics.zone_counts,
                "persons": current.get(0, 0),
                "vehicles": sum(current.get(class_id, 0) for class_id in vehicle_classes),
                "tracks": len(result.tracks),
            },
        }

        messages = [build_tracking_message(result), counts_message]
        messages.extend(event.model_dump(mode="json") for event in analytics.events)
        messages.extend(alert.model_dump(mode="json") for alert in alerts)

        with self._client.pipeline(transaction=False) as pipeline:
            for message in messages:
                pipeline.publish(self.channel, json.dumps(message, allow_nan=False))
            pipeline.execute()

    def publish_status(self, camera_id: str, event_type: str, **details: object) -> None:
        message = {
            "type": "camera_status",
            "camera_id": camera_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": {"event_type": event_type, **details},
        }
        self._client.publish(self.channel, json.dumps(message, allow_nan=False))

    def publish_heartbeat(self, camera_id: str, **details: object) -> None:
        message = {
            "type": "heartbeat",
            "camera_id": camera_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": details,
        }
        encoded = json.dumps(message, allow_nan=False)
        with self._client.pipeline(transaction=False) as pipeline:
            pipeline.set(heartbeat_key(camera_id), encoded, ex=HEARTBEAT_TTL_SECONDS)
            pipeline.publish(self.channel, encoded)
            pipeline.execute()

    def close(self) -> None:
        """Release the Redis connection when the worker stops."""
        self._client.close()