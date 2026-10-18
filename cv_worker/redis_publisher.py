"""Publish tracking results using the backend's Redis message format."""

import json
from datetime import datetime, timezone

from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from contracts.tracking import FrameResult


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
            # Surface connection errors without automatically resending a frame.
            retry=Retry(NoBackoff(), 0),
        )

    def ping(self) -> bool:
        """Check whether the Redis server is reachable."""
        return bool(self._client.ping())

    def publish(self, result: FrameResult) -> int:
        """Send one frame; return the number of subscribed clients."""
        message = build_tracking_message(result)
        encoded_message = json.dumps(message, allow_nan=False)
        return self._client.publish(self.channel, encoded_message)

    def close(self) -> None:
        """Release the Redis connection when the worker stops."""
        self._client.close()