from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.models import Alert, Event, MinuteAggregate, RuleConfig
from app.repositories.alerts import (
    alert_stats,
    get_alert,
    list_alerts,
    list_alerts_filtered,
)
from app.services.aggregation import aggregate_events, minute_start


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(engine):
    testing_session = sessionmaker(bind=engine, expire_on_commit=False)
    session = testing_session()
    yield session
    session.close()


def _dt(
    year: int,
    month: int,
    day: int,
    hour: int = 0,
    minute: int = 0,
    second: int = 0,
    microsecond: int = 0,
) -> datetime:
    return datetime(
        year, month, day, hour, minute, second, microsecond, tzinfo=timezone.utc
    )


def _alert(alert_id: str, **kwargs) -> Alert:
    data = {
        "alert_id": alert_id,
        "camera_id": "cam-001",
        "rule_type": "zone_entry",
        "event_type": "entered_zone",
        "severity": "warning",
        "status": "active",
        "title": "Alert",
        "description": "description",
        "triggered_at": _dt(2026, 11, 20, 10, 0),
    }
    data.update(kwargs)
    return Alert(**data)


def _event(event_id: str, timestamp: datetime, **kwargs) -> Event:
    data = {
        "event_id": event_id,
        "camera_id": "cam-001",
        "event_type": "entered_zone",
        "timestamp": timestamp,
    }
    data.update(kwargs)
    return Event(**data)


def test_list_alerts_filtered(db_session):
    db_session.add_all(
        [
            _alert("alert-1"),
            _alert(
                "alert-2",
                camera_id="cam-002",
                severity="critical",
                status="resolved",
                triggered_at=_dt(2026, 11, 20, 10, 5),
            ),
            _alert(
                "alert-3",
                severity="info",
                triggered_at=_dt(2026, 11, 20, 10, 10),
            ),
        ]
    )
    db_session.commit()

    assert [
        alert.alert_id
        for alert in list_alerts_filtered(
            db_session, camera_id="cam-002", severity="critical", status="resolved"
        )
    ] == ["alert-2"]
    assert [
        alert.alert_id
        for alert in list_alerts_filtered(
            db_session,
            since=_dt(2026, 11, 20, 10, 5),
            until=_dt(2026, 11, 20, 10, 10),
        )
    ] == ["alert-3", "alert-2"]
    assert [
        alert.alert_id
        for alert in list_alerts_filtered(db_session, limit=1, offset=1)
    ] == ["alert-2"]


def test_alert_stats(db_session):
    db_session.add_all(
        [
            _alert("alert-1"),
            _alert("alert-2", severity="critical", status="resolved"),
            _alert("alert-3", rule_type="dwell_time"),
        ]
    )
    db_session.commit()

    stats = alert_stats(db_session)
    assert stats["total"] == 3
    assert stats["by_status"] == {"active": 2, "resolved": 1}
    assert stats["by_severity"] == {"warning": 2, "critical": 1}
    assert stats["by_rule_type"] == {"zone_entry": 2, "dwell_time": 1}


def test_get_alert_and_list_alerts(db_session):
    db_session.add_all([_alert("alert-1"), _alert("alert-2", camera_id="cam-002")])
    db_session.commit()

    assert get_alert(db_session, "alert-1").alert_id == "alert-1"
    assert get_alert(db_session, "missing") is None
    assert [alert.alert_id for alert in list_alerts(db_session, "cam-002")] == [
        "alert-2"
    ]


def test_minute_start():
    assert minute_start(_dt(2026, 11, 20, 10, 5, 42, 123456)) == _dt(
        2026, 11, 20, 10, 5
    )


def test_aggregate_events_groups_by_camera_metric_and_minute(db_session):
    db_session.add_all(
        [
            _event("event-1", _dt(2026, 11, 20, 10, 0, 5)),
            _event("event-2", _dt(2026, 11, 20, 10, 0, 45)),
            _event("event-3", _dt(2026, 11, 20, 10, 1, 10)),
            _event(
                "event-4",
                _dt(2026, 11, 20, 10, 0, 20),
                camera_id="cam-002",
                event_type="line_crossed",
            ),
            _event("event-5", _dt(2026, 11, 20, 9, 59, 30)),
        ]
    )
    db_session.commit()

    rows = aggregate_events(db_session, since=_dt(2026, 11, 20, 10, 0))

    assert rows == 3
    aggregated = {
        (row.camera_id, row.metric_name, row.bucket_start): row.value
        for row in db_session.query(MinuteAggregate).all()
    }
    assert aggregated == {
        ("cam-001", "entered_zone", _dt(2026, 11, 20, 10, 0).replace(tzinfo=None)): 2,
        ("cam-001", "entered_zone", _dt(2026, 11, 20, 10, 1).replace(tzinfo=None)): 1,
        ("cam-002", "line_crossed", _dt(2026, 11, 20, 10, 0).replace(tzinfo=None)): 1,
    }


def test_aggregate_events_updates_existing_buckets(db_session):
    db_session.add(_event("event-1", _dt(2026, 11, 20, 10, 0, 5)))
    db_session.commit()

    assert aggregate_events(db_session, since=_dt(2026, 11, 20, 10, 0)) == 1
    db_session.add(_event("event-2", _dt(2026, 11, 20, 10, 0, 35)))
    db_session.commit()
    assert aggregate_events(db_session, since=_dt(2026, 11, 20, 10, 0)) == 1

    rows = db_session.query(MinuteAggregate).all()
    assert len(rows) == 1
    assert rows[0].value == 2
    assert rows[0].granularity == "minute"


def test_rule_config_defaults(db_session):
    config = RuleConfig(
        camera_id="cam-001",
        zone_id="zone-001",
        name="Entrance",
        rule_type="zone_entry",
    )
    db_session.add(config)
    db_session.commit()

    assert config.config_id
    assert config.enabled is True
    assert config.severity == "warning"
    assert config.config_metadata == {}
