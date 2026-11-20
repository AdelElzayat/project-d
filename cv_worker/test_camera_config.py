import json
from io import BytesIO

from contracts.zone_events import RuleType
from cv_worker import camera_config
from cv_worker.camera_config import load_camera_config


def fake_responses(responses):
    def fake_urlopen(request, timeout):
        assert timeout == 5
        for path, payload in responses.items():
            if request.full_url.endswith(path):
                return BytesIO(json.dumps(payload).encode())
        raise AssertionError(f"Unexpected URL: {request.full_url}")

    return fake_urlopen


def test_load_camera_config_prefers_configured_rules(monkeypatch):
    responses = {
        "/auth/login": {"access_token": "token-1"},
        "/cameras/cam-01": {
            "camera_id": "cam-01",
            "stream_url": "rtsp://example.test/stream",
        },
        "/zones": {
            "zones": [
                {
                    "zone_id": "zone-1",
                    "camera_id": "cam-01",
                    "name": "Restricted",
                    "enabled": True,
                    "geometry": {
                        "type": "polygon",
                        "points": [(0, 0), (100, 0), (100, 100), (0, 100)],
                    },
                }
            ]
        },
        "/lines": {"lines": []},
        "/rules?camera_id=cam-01": [
            {
                "camera_id": "cam-01",
                "zone_id": "zone-1",
                "name": "Zone exit",
                "rule_type": "zone_exit",
                "enabled": True,
                "cooldown_ms": 0,
                "severity": "critical",
                "metadata": {"owner": "qa"},
            }
        ],
    }
    monkeypatch.setattr(camera_config, "urlopen", fake_responses(responses))

    config = load_camera_config(
        "http://backend.test/", "cam-01", "operator", "secret"
    )

    assert config.source == "rtsp://example.test/stream"
    assert len(config.rules) == 1
    rule = config.rules[0]
    assert rule.rule_type == RuleType.ZONE_EXIT
    assert rule.cooldown_ms == 0
    assert rule.metadata == {"owner": "qa", "severity": "critical"}


def test_load_camera_config_falls_back_to_implicit_rules(monkeypatch):
    responses = {
        "/auth/login": {"access_token": "token-1"},
        "/cameras/cam-01": {"camera_id": "cam-01", "stream_url": None},
        "/zones": {
            "zones": [
                {
                    "zone_id": "zone-1",
                    "camera_id": "cam-01",
                    "name": "Restricted",
                    "enabled": True,
                    "geometry": {
                        "coordinate_space": "percent",
                        "points": [(0, 0), (50, 0), (50, 50)],
                    },
                }
            ]
        },
        "/lines": {
            "lines": [
                {
                    "line_id": "line-1",
                    "camera_id": "cam-01",
                    "name": "Entrance",
                    "enabled": True,
                    "rule_type": "line_crossing",
                    "geometry": {
                        "type": "line",
                        "points": [(0, 10), (100, 10)],
                    },
                }
            ]
        },
        "/rules?camera_id=cam-01": [],
    }
    monkeypatch.setattr(camera_config, "urlopen", fake_responses(responses))

    config = load_camera_config(
        "http://backend.test", "cam-01", "operator", "secret"
    )

    assert config.source is None
    assert {rule.rule_type for rule in config.rules} == {
        RuleType.ZONE_ENTRY,
        RuleType.LINE_CROSSING,
    }
    assert config.percent_rule_ids == {"zone-1"}
    converted = config.rules_in_pixels(200, 100)
    assert converted[0].geometry.points == [(0.0, 0.0), (100.0, 0.0), (100.0, 50.0)]
