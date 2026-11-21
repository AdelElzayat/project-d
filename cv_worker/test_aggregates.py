import json
from datetime import datetime, timezone
from io import BytesIO

from contracts.analytics import AnalyticsResult
from contracts.zone_events import Event, EventPayload, EventType
from cv_worker import aggregates, backend_client
from cv_worker.aggregates import MinuteAggregator
from cv_worker.backend_client import BackendClient


def make_analytics(**overrides):
    values = {
        "current_counts": {0: 2, 2: 1},
        "total_unique_counts": {0: 2, 2: 1},
        "movements": [],
        "zone_counts": {"zone-1": {0: 1}},
    }
    values.update(overrides)
    return AnalyticsResult(**values)


def test_minute_aggregator_flushes_when_bucket_changes(monkeypatch):
    buckets = iter(
        [
            datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
            datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
            datetime(2026, 11, 20, 10, 1, tzinfo=timezone.utc),
        ]
    )
    monkeypatch.setattr(aggregates, "_minute_bucket", lambda: next(buckets))
    aggregator = MinuteAggregator("cam-01")

    assert aggregator.update(make_analytics(), event_count=1) == []
    ready = aggregator.update(make_analytics(), event_count=0)

    by_metric = {item["metric_name"]: item for item in ready}
    assert by_metric["person_count"]["value"] == 2
    assert by_metric["vehicle_count"]["value"] == 1
    assert by_metric["event_count"]["value"] == 1
    assert by_metric["class_2_count"]["value"] == 1
    assert by_metric["zone_zone-1_class_0_count"]["value"] == 1
    assert by_metric["person_count"]["bucket_start"].endswith("10:00:00+00:00")
    assert all(item["granularity"] == "minute" for item in ready)

    final = aggregator.flush()
    assert {item["metric_name"] for item in final} == {
        "class_0_count",
        "class_2_count",
        "event_count",
        "person_count",
        "track_count",
        "vehicle_count",
        "zone_zone-1_class_0_count",
    }
    assert next(item for item in final if item["metric_name"] == "person_count")[
        "bucket_start"
    ].endswith("10:01:00+00:00")


def test_minute_aggregator_reports_zone_entry_and_exit_counts(monkeypatch):
    bucket = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(aggregates, "_minute_bucket", lambda: bucket)
    aggregator = MinuteAggregator("cam-01")
    event = Event(
        camera_id="cam-01",
        timestamp=bucket,
        payload=EventPayload(
            event_type=EventType.ENTERED_ZONE,
            event_id="evt-1",
            zone_id="zone-1",
        ),
    )
    exited = Event(
        camera_id="cam-01",
        timestamp=bucket,
        payload=EventPayload(
            event_type=EventType.EXITED_ZONE,
            event_id="evt-2",
            zone_id="zone-1",
        ),
    )
    analytics = make_analytics().model_copy(
        update={"events": [event, exited, exited], "zone_counts": {"zone-1": {0: 1}}}
    )

    aggregator.update(analytics, event_count=3)
    values = {item["metric_name"]: item["value"] for item in aggregator.flush()}

    assert values["zone_zone-1_entries"] == 1
    assert values["zone_zone-1_exits"] == 2
    assert values["event_count"] == 3


def test_minute_aggregator_averages_counts_and_sums_events(monkeypatch):
    bucket = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(aggregates, "_minute_bucket", lambda: bucket)
    aggregator = MinuteAggregator("cam-01")

    aggregator.update(
        make_analytics(current_counts={0: 2, 2: 1}, zone_counts={"zone-1": {0: 1}}),
        event_count=1,
    )
    aggregator.update(
        make_analytics(current_counts={0: 1, 2: 3}, zone_counts={}),
        event_count=0,
    )
    aggregator.update(
        make_analytics(current_counts={0: 3, 2: 2}, zone_counts={"zone-1": {0: 2}}),
        event_count=2,
    )

    values = {item["metric_name"]: item["value"] for item in aggregator.flush()}
    assert values["person_count"] == 2
    assert values["vehicle_count"] == 2
    assert values["track_count"] == 4
    assert values["class_0_count"] == 2
    assert values["class_2_count"] == 2
    assert values["zone_zone-1_class_0_count"] == 2
    assert values["event_count"] == 3
    assert aggregator.flush() == []


def test_metric_name_preserves_short_names_and_disambiguates_long_ones():
    assert aggregates._metric_name("person_count") == "person_count"
    assert aggregates._metric_name("a" * 64) == "a" * 64

    shared = "zone_" + "prefix-" * 20
    first = aggregates._metric_name(shared + "alpha")
    second = aggregates._metric_name(shared + "beta")

    assert first != second
    assert len(first) == len(second) == aggregates.METRIC_NAME_MAX_LENGTH
    assert first == aggregates._metric_name(shared + "alpha")
    assert first.startswith(shared[: aggregates.METRIC_NAME_MAX_LENGTH - 9])
    assert "~" in first and "~" in second


def test_minute_aggregator_keeps_long_zone_metrics_separate(monkeypatch):
    bucket = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(aggregates, "_minute_bucket", lambda: bucket)
    aggregator = MinuteAggregator("cam-01")
    shared = "zone_" + "prefix-" * 20
    analytics = make_analytics().model_copy(
        update={"zone_counts": {shared + "alpha": {0: 1}, shared + "beta": {0: 3}}}
    )

    aggregator.update(analytics)
    values = {item["metric_name"]: item["value"] for item in aggregator.flush()}

    expected_names = {
        aggregates._metric_name(f"zone_{zone_id}_class_0_count")
        for zone_id in (shared + "alpha", shared + "beta")
    }
    named = {
        name: value for name, value in values.items() if name in expected_names
    }
    assert len(named) == 2
    assert sorted(named.values()) == [1, 3]
    assert all(len(name) <= aggregates.METRIC_NAME_MAX_LENGTH for name in named)


def test_minute_aggregator_flush_without_updates_is_empty():
    assert MinuteAggregator("cam-01").flush() == []


def test_backend_client_posts_aggregate_with_token(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["method"] = request.get_method()
        captured["headers"] = request.headers
        captured["body"] = json.loads(request.data)
        assert timeout == 5
        return BytesIO(b"{}")

    monkeypatch.setattr(backend_client, "urlopen", fake_urlopen)
    client = BackendClient("http://backend.test/", "token-1")

    client.post_aggregate(
        {
            "camera_id": "cam-01",
            "metric_name": "person_count",
            "bucket_start": "2026-11-20T10:00:00Z",
            "value": 3,
            "granularity": "minute",
        }
    )

    assert captured["url"] == "http://backend.test/aggregates"
    assert captured["method"] == "POST"
    assert captured["headers"]["Authorization"] == "Bearer token-1"
    assert captured["body"]["value"] == 3
