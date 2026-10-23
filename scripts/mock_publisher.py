import argparse
import json
import time
from datetime import datetime, timezone

from contracts.zone_events import Event as ContractEvent
from contracts.zone_events import EventPayload, EventType, RuleType

try:
    from redis import Redis
except Exception:  # noqa: BLE001
    Redis = None


def build_message(camera_id, sequence):
    event = ContractEvent(
        camera_id=camera_id,
        timestamp=datetime.now(timezone.utc),
        payload=EventPayload(
            event_id=f"mock-{sequence:04d}",
            event_type=EventType.TRACK_UPDATED,
            zone_id="mock-zone",
            rule_type=RuleType.IN_ZONE,
            track_id=sequence,
            class_id=0,
            confidence=0.9,
        ),
    )
    return {
        "type": "event",
        "camera_id": event.camera_id,
        "timestamp": event.timestamp.isoformat(),
        "payload": event.payload.model_dump(mode="json"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--redis-url", default="redis://localhost:6379/0")
    parser.add_argument("--channel", default="camera:stream")
    parser.add_argument("--camera-id", default="cam-01")
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--interval", type=float, default=0.2)
    args = parser.parse_args()
    if Redis is None:
        raise RuntimeError("redis package is not installed")
    client = Redis.from_url(args.redis_url, decode_responses=True)
    for sequence in range(max(args.count, 1)):
        client.publish(args.channel, json.dumps(build_message(args.camera_id, sequence)))
        time.sleep(max(args.interval, 0))
    client.close()


if __name__ == "__main__":
    main()
