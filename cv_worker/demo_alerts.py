"""Opt-in restricted-zone demo while the shared Week 5 rule engine is pending."""

from contracts.zone_events import (
    Alert,
    AlertPayload,
    Event,
    EventType,
    RuleType,
    ZoneConfig,
)

DEMO_ZONE_ID = "__worker_demo_restricted_zone__"
DEMO_COOLDOWN_SECONDS = 3.0


def demo_zone(camera_id: str, bounds: list[float]) -> ZoneConfig:
    left, top, right, bottom = bounds
    if not (0 <= left < right <= 100 and 0 <= top < bottom <= 100):
        raise ValueError("Demo zone coordinates must form a rectangle within 0–100 percent.")
    return ZoneConfig(
        zone_id=DEMO_ZONE_ID,
        camera_id=camera_id,
        name="Demo restricted zone",
        geometry={
            "type": "polygon",
            "points": [(left, top), (right, top), (right, bottom), (left, bottom)],
        },
        rule_type=RuleType.ZONE_ENTRY,
    )


class DemoRestrictedZoneAlerts:
    def __init__(self) -> None:
        self._last_alert_at: dict[tuple[str, str, int], float] = {}

    def evaluate(self, events: list[Event], timestamp: float) -> list[Alert]:
        alerts = []
        for event in events:
            payload = event.payload
            if (
                payload.zone_id != DEMO_ZONE_ID
                or payload.event_type != EventType.ENTERED_ZONE
                or payload.track_id is None
            ):
                continue
            payload.metadata["demo"] = True
            self._last_alert_at = {
                key: previous for key, previous in self._last_alert_at.items()
                if timestamp - previous < DEMO_COOLDOWN_SECONDS
            }
            key = (event.camera_id, payload.zone_id, payload.track_id)
            if key in self._last_alert_at:
                continue
            self._last_alert_at[key] = timestamp
            alerts.append(
                Alert(
                    camera_id=event.camera_id,
                    timestamp=event.timestamp,
                    payload=AlertPayload(
                        alert_id=payload.event_id,
                        event_id=payload.event_id,
                        zone_id=payload.zone_id,
                        rule_type=RuleType.ZONE_ENTRY,
                        event_type=payload.event_type,
                        title="Demo restricted-zone entry",
                        description=f"Track {payload.track_id} entered the demo restricted zone.",
                        triggered_at=event.timestamp,
                        track_id=payload.track_id,
                        class_id=payload.class_id,
                        source="cv_worker",
                        metadata={"demo": True},
                    ),
                )
            )
        return alerts
