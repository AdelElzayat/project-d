import json
import sys
from argparse import Namespace
from time import monotonic

import numpy as np

from contracts.analytics import AnalyticsResult
from contracts.detection import Detection
from contracts.tracking import FrameResult, Track
from contracts.zone_events import (
    Alert,
    AlertPayload,
    EventType,
    PolygonGeometry,
    RuleType,
    ZoneConfig,
)
from cv_worker import worker
from cv_worker.camera_config import CameraConfig
from cv_worker.frame_capture import CapturedFrame
from cv_worker.redis_publisher import (
    HEARTBEAT_TTL_SECONDS,
    RedisPublisher,
    heartbeat_key,
)
from cvcore.rules import RuleEngine


class FakePipeline:
    def __init__(self, redis):
        self.redis = redis

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def publish(self, channel, message):
        self.redis.publish(channel, message)

    def set(self, key, value, ex=None):
        self.redis.set(key, value, ex=ex)

    def execute(self):
        return []


class FakeRedis:
    def __init__(self):
        self.messages = []
        self.values = {}

    def publish(self, channel, message):
        self.messages.append((channel, json.loads(message)))

    def set(self, key, value, ex=None):
        self.values[key] = (value, ex)

    def pipeline(self, transaction=True):
        return FakePipeline(self)


def make_publisher():
    publisher = RedisPublisher()
    client = FakeRedis()
    publisher._client = client
    return publisher, client


def make_frame_result():
    return FrameResult(
        frame_id=1,
        timestamp=1.0,
        camera_id="cam-01",
        tracks=[
            Track(
                track_id=1,
                class_id=0,
                confidence=0.9,
                bbox=(10.0, 10.0, 20.0, 20.0),
                camera_id="cam-01",
            )
        ],
    )


def make_analytics():
    return AnalyticsResult(current_counts={0: 1}, total_unique_counts={0: 1}, movements=[])


def make_alert():
    return Alert(
        camera_id="cam-01",
        payload=AlertPayload(
            alert_id="alert-1",
            rule_type=RuleType.ZONE_ENTRY,
            event_type=EventType.ENTERED_ZONE,
            title="Restricted zone activity",
            description="Track 1 entered the restricted zone.",
            track_id=1,
        ),
    )


def test_publish_frame_forwards_rule_alerts():
    publisher, client = make_publisher()
    publisher.publish_frame(make_frame_result(), make_analytics(), alerts=[make_alert()])

    types = [message["type"] for _, message in client.messages]
    assert types == ["tracks", "counts", "alert"]
    assert client.messages[-1][1]["payload"]["alert_id"] == "alert-1"


def test_mjpeg_stream_url_uses_advertised_host_only_for_publishing():
    stream = FakeStream("127.0.0.1", 8001)
    args = make_worker_args(mjpeg_public_host="public.test")
    assert worker.mjpeg_stream_url(args, stream) == (
        "http://public.test:8001/stream.mjpg"
    )
    assert stream.url == "http://127.0.0.1:8001"
    assert worker.mjpeg_stream_url(make_worker_args(), stream) == (
        "http://127.0.0.1:8001/stream.mjpg"
    )


def test_publish_status_and_heartbeat():
    publisher, client = make_publisher()
    publisher.publish_status("cam-01", "source_disconnected", path="sample.mp4")
    publisher.publish_heartbeat("cam-01", fps=12.5, dropped_frames=2)

    status = client.messages[0][1]
    assert status["type"] == "camera_status"
    assert status["payload"]["event_type"] == "source_disconnected"
    assert status["payload"]["path"] == "sample.mp4"

    heartbeat = client.messages[1][1]
    assert heartbeat["type"] == "heartbeat"
    assert heartbeat["payload"]["fps"] == 12.5
    value, ttl = client.values[heartbeat_key("cam-01")]
    assert json.loads(value) == heartbeat
    assert ttl == HEARTBEAT_TTL_SECONDS


class FailingDetector:
    def detect(self, frame, camera_id):
        raise RuntimeError("boom")


class OkDetector:
    def detect(self, frame, camera_id):
        return ["detections"]


def test_detect_and_report_emits_failure_once():
    statuses = []

    def report_status(event_type, **details):
        statuses.append((event_type, details))

    result, ok = worker.detect_and_report(
        FailingDetector(), None, "cam-01", was_ok=None, report_status=report_status
    )
    assert result is None and ok is False
    assert [event for event, _ in statuses] == ["detection_failure"]
    assert statuses[0][1]["phase"] == "inference"

    worker.detect_and_report(
        FailingDetector(), None, "cam-01", was_ok=False, report_status=report_status
    )
    assert len(statuses) == 1

    result, ok = worker.detect_and_report(
        OkDetector(), None, "cam-01", was_ok=False, report_status=report_status
    )
    assert result == ["detections"] and ok is True


def test_rule_engine_alerts_are_published():
    zone = ZoneConfig(
        zone_id="zone-1",
        camera_id="cam-01",
        name="Restricted",
        geometry=PolygonGeometry(points=[(0, 0), (100, 0), (100, 100), (0, 100)]),
        rule_type=RuleType.ZONE_ENTRY,
    )
    alerts = RuleEngine().evaluate(
        make_frame_result().tracks, [zone], timestamp=1.0
    )
    assert len(alerts) == 1

    publisher, client = make_publisher()
    publisher.publish_frame(make_frame_result(), make_analytics(), alerts=alerts)
    assert [message["type"] for _, message in client.messages][-1] == "alert"


class FakePublisher:
    def __init__(self, redis_url):
        self.channel = "camera:stream"
        self.frames = []
        self.statuses = []
        self.heartbeats = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def ping(self):
        return True

    def publish_frame(self, result, analytics, *, alerts=()):
        self.frames.append((result, analytics, list(alerts)))

    def publish_status(self, camera_id, event_type, **details):
        self.statuses.append((event_type, details))

    def publish_heartbeat(self, camera_id, **details):
        self.heartbeats.append(details)

    def close(self):
        pass


class FakeStream:
    def __init__(self, host, port):
        self.url = "http://127.0.0.1:8001"

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def publish(self, frame, *, frame_id):
        pass

    def finish(self):
        pass


class FakeFrameCapture:
    def __init__(self, source, *, loop, retry, queue_size, report_status):
        now = monotonic()
        self.connected = True
        self.dropped_frames = 0
        self._report_status = report_status
        self._frames = iter(
            [
                CapturedFrame(
                    np.zeros((4, 4, 3), dtype=np.uint8), 30.0, 0, 1.0, now
                ),
                CapturedFrame(
                    np.zeros((4, 4, 3), dtype=np.uint8), 30.0, 0, 2.0, now
                ),
            ]
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def read(self, *, timeout):
        self._report_status("source_disconnected", path="sample.mp4")
        return next(self._frames)


class FakeWorkerDetector:
    def __init__(self, **kwargs):
        self.calls = 0

    def detect(self, frame, camera_id):
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("boom")
        return [
            Detection(
                camera_id=camera_id,
                class_id=0,
                confidence=0.9,
                bbox=(1.0, 1.0, 2.0, 2.0),
            )
        ]


def test_worker_publishes_alerts_statuses_and_heartbeats(monkeypatch):
    zone = ZoneConfig(
        zone_id="zone-1",
        camera_id="cam-01",
        name="Restricted",
        geometry=PolygonGeometry(points=[(0, 0), (4, 0), (4, 4), (0, 4)]),
        rule_type=RuleType.ZONE_ENTRY,
    )
    config = CameraConfig(rules=[zone])
    args = Namespace(
        camera_id="cam-01",
        redis_url="redis://localhost:6379/0",
        model=None,
        confidence=0.25,
        classes=None,
        device="cpu",
        host="127.0.0.1",
        port=8001,
        show=False,
        open_browser=False,
        max_frames=0,
        exit_on_end=True,
        frame_queue_size=2,
        track_thresh=0.5,
        low_thresh=0.1,
        match_thresh=0.8,
        max_time_lost=30,
    )
    publishers = []

    def publisher_factory(redis_url):
        publisher = FakePublisher(redis_url)
        publishers.append(publisher)
        return publisher

    monkeypatch.setattr(worker, "RedisPublisher", publisher_factory)
    monkeypatch.setattr(worker, "YOLODetector", FakeWorkerDetector)
    monkeypatch.setattr(worker, "MJPEGServer", FakeStream)
    monkeypatch.setattr(worker, "FrameCapture", FakeFrameCapture)
    monkeypatch.setattr(worker, "draw_tracks", lambda frame, tracks, trajectories: frame)
    monkeypatch.setattr(worker, "draw_analytics", lambda frame, result, analytics: frame)

    worker.run_worker(args, "sample.mp4", config, loop=False, retry=False)

    assert len(publishers) == 1
    published = publishers[0]
    assert len(published.frames) == 1
    assert len(published.frames[0][2]) == 1
    assert {event for event, _ in published.statuses} == {
        "detection_failure",
        "source_disconnected",
    }
    assert published.heartbeats
    assert published.heartbeats[-1]["finished"] is True


class CropRecordingDetector:
    def __init__(self, **kwargs):
        self.shapes = []

    def detect(self, frame, camera_id):
        self.shapes.append(frame.shape[:2])
        return [
            Detection(
                camera_id=camera_id,
                class_id=0,
                confidence=0.9,
                bbox=(1.0, 1.0, 3.0, 3.0),
            )
        ]


class CropFrameCapture:
    def __init__(self, source, *, loop, retry, queue_size, report_status):
        self.connected = True
        self.dropped_frames = 0
        self._frames = iter(
            [CapturedFrame(np.zeros((10, 10, 3), dtype=np.uint8), 30.0, 0, 1.0, monotonic())]
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def read(self, *, timeout):
        return next(self._frames)


def test_worker_crops_detection_and_preserves_full_frame_coordinates(monkeypatch):
    args = Namespace(
        camera_id="cam-01",
        redis_url="redis://localhost:6379/0",
        model=None,
        confidence=0.25,
        classes=None,
        device="cpu",
        host="127.0.0.1",
        port=8001,
        show=False,
        open_browser=False,
        max_frames=1,
        exit_on_end=True,
        frame_queue_size=2,
        crop=(2, 3, 4, 4),
        track_thresh=0.5,
        low_thresh=0.1,
        match_thresh=0.8,
        max_time_lost=30,
    )
    publisher = FakePublisher(args.redis_url)
    detector = CropRecordingDetector()

    monkeypatch.setattr(worker, "RedisPublisher", lambda redis_url: publisher)
    monkeypatch.setattr(worker, "YOLODetector", lambda **kwargs: detector)
    monkeypatch.setattr(worker, "MJPEGServer", FakeStream)
    monkeypatch.setattr(worker, "FrameCapture", CropFrameCapture)
    monkeypatch.setattr(worker, "draw_tracks", lambda frame, tracks, trajectories: frame)
    monkeypatch.setattr(worker, "draw_analytics", lambda frame, result, analytics: frame)

    worker.run_worker(args, "sample.mp4", CameraConfig(), loop=False, retry=False)

    assert detector.shapes == [(4, 4)]
    assert len(publisher.frames) == 1
    tracks = publisher.frames[0][0].tracks
    assert tracks[0].bbox == (3.0, 4.0, 5.0, 6.0)


class ResolutionFrameCapture:
    def __init__(self, source, *, loop, retry, queue_size, report_status):
        self.connected = True
        self.dropped_frames = 0
        self._frames = iter(
            [CapturedFrame(np.zeros((8, 8, 3), dtype=np.uint8), 30.0, 0, 1.0, monotonic())]
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def read(self, *, timeout):
        return next(self._frames)


class ResolutionRecordingDetector:
    def __init__(self, **kwargs):
        self.shapes = []

    def detect(self, frame, camera_id):
        self.shapes.append(frame.shape[:2])
        return [
            Detection(
                camera_id=camera_id,
                class_id=0,
                confidence=0.9,
                bbox=(0.0, 0.0, 4.0, 2.0),
            )
        ]


def test_worker_uses_configured_resolution_and_restores_coordinates(monkeypatch):
    publisher = FakePublisher("redis://localhost:6379/0")
    args = make_worker_args(max_frames=1, resolution=(4, 2))
    detector = ResolutionRecordingDetector()

    monkeypatch.setattr(worker, "RedisPublisher", lambda redis_url: publisher)
    monkeypatch.setattr(worker, "YOLODetector", lambda **kwargs: detector)
    monkeypatch.setattr(worker, "MJPEGServer", FakeStream)
    monkeypatch.setattr(worker, "FrameCapture", ResolutionFrameCapture)
    monkeypatch.setattr(worker, "draw_tracks", lambda frame, tracks, trajectories: frame)
    monkeypatch.setattr(worker, "draw_analytics", lambda frame, result, analytics: frame)

    worker.run_worker(args, "sample.mp4", CameraConfig(), loop=False, retry=False)

    assert detector.shapes == [(2, 4)]
    assert publisher.frames[0][0].tracks[0].bbox == (0.0, 0.0, 8.0, 8.0)


def test_worker_main_applies_selected_model_size(monkeypatch, tmp_path):
    from cv_worker import worker_cli

    selected = {}
    source = tmp_path / "cv_worker" / "videos" / "sample.mp4"
    source.parent.mkdir(parents=True)
    source.touch()
    (tmp_path / "yolov8n.pt").touch()
    (tmp_path / "yolov8s.pt").touch()
    monkeypatch.setattr(worker_cli, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(worker, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        worker,
        "run_worker",
        lambda args, source, config, **kwargs: selected.update(model=args.model),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["worker", "--model-size", "s", "--source", str(source), "--max-frames", "1"],
    )

    worker.main()

    assert selected["model"] == tmp_path / "yolov8s.pt"


def run_main_with_args(monkeypatch, tmp_path, extra_args):
    from cv_worker import worker_cli

    selected = {}
    source = tmp_path / "cv_worker" / "videos" / "sample.mp4"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.touch()
    for filename in ("yolov8n.pt", "yolov8s.pt"):
        (tmp_path / filename).touch()
    monkeypatch.setattr(worker_cli, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(worker, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        worker,
        "run_worker",
        lambda args, source, config, **kwargs: selected.update(
            model=args.model,
            inference_size=args.inference_size,
        ),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["worker", "--source", str(source), "--max-frames", "1", *extra_args],
    )
    worker.main()
    return selected


def test_worker_main_honors_explicit_model_without_explicit_model_size(monkeypatch, tmp_path):
    custom = tmp_path / "custom.pt"
    custom.touch()
    selected = run_main_with_args(monkeypatch, tmp_path, ["--model", str(custom)])
    assert selected["model"] == custom


def test_worker_main_explicit_model_size_beats_explicit_model(monkeypatch, tmp_path):
    custom = tmp_path / "custom.pt"
    custom.touch()
    selected = run_main_with_args(
        monkeypatch, tmp_path, ["--model", str(custom), "--model-size", "s"]
    )
    assert selected["model"] == tmp_path / "yolov8s.pt"


def test_worker_main_follows_resolution_for_inference_size(monkeypatch, tmp_path):
    selected = run_main_with_args(monkeypatch, tmp_path, ["--resolution", "320x240"])
    assert selected["inference_size"] == 320


def test_worker_main_explicit_inference_size_beats_resolution(monkeypatch, tmp_path):
    selected = run_main_with_args(
        monkeypatch,
        tmp_path,
        ["--resolution", "320x240", "--inference-size", "512"],
    )
    assert selected["inference_size"] == 512


def test_worker_forwards_inference_size_to_detector(monkeypatch):
    recorded = {}

    class RecordingDetector:
        def __init__(self, **kwargs):
            recorded.update(kwargs)

        def detect(self, frame, camera_id):
            return []

    monkeypatch.setattr(worker, "RedisPublisher", lambda redis_url: FakePublisher(redis_url))
    monkeypatch.setattr(worker, "YOLODetector", RecordingDetector)
    monkeypatch.setattr(worker, "MJPEGServer", FakeStream)
    monkeypatch.setattr(worker, "FrameCapture", FakeFrameCapture)
    monkeypatch.setattr(worker, "draw_tracks", lambda frame, tracks, trajectories: frame)
    monkeypatch.setattr(worker, "draw_analytics", lambda frame, result, analytics: frame)

    worker.run_worker(
        make_worker_args(max_frames=1, inference_size=512),
        "sample.mp4",
        CameraConfig(),
        loop=False,
        retry=False,
    )

    assert recorded["imgsz"] == 512


def test_worker_cli_defaults_follow_benchmark_selection():
    from cv_worker.worker_cli import build_parser

    args = build_parser().parse_args([])

    assert args.model.name == "yolov8n.pt"
    assert args.model_size == "n"
    assert args.frame_skip == 0
    assert args.resolution is None
    assert args.classes == (0, 2)


def test_publish_frame_forwards_zone_counts():
    analytics = make_analytics().model_copy(
        update={"zone_counts": {"zone-1": {0: 1}}}
    )

    publisher, client = make_publisher()
    publisher.publish_frame(make_frame_result(), analytics)

    counts = next(message for _, message in client.messages if message["type"] == "counts")
    assert counts["payload"]["zone_counts"] == {"zone-1": {"0": 1}}


def patch_worker_pipeline(monkeypatch, publisher):
    monkeypatch.setattr(worker, "RedisPublisher", lambda redis_url: publisher)
    monkeypatch.setattr(worker, "YOLODetector", FakeWorkerDetector)
    monkeypatch.setattr(worker, "MJPEGServer", FakeStream)
    monkeypatch.setattr(worker, "FrameCapture", FakeFrameCapture)
    monkeypatch.setattr(worker, "draw_tracks", lambda frame, tracks, trajectories: frame)
    monkeypatch.setattr(worker, "draw_analytics", lambda frame, result, analytics: frame)


def make_worker_args(**overrides):
    values = {
        "camera_id": "cam-01",
        "redis_url": "redis://localhost:6379/0",
        "model": None,
        "confidence": 0.25,
        "classes": None,
        "device": "cpu",
        "host": "127.0.0.1",
        "port": 8001,
        "show": False,
        "open_browser": False,
        "max_frames": 0,
        "exit_on_end": True,
        "frame_queue_size": 2,
        "track_thresh": 0.5,
        "low_thresh": 0.1,
        "match_thresh": 0.8,
        "max_time_lost": 30,
    }
    values.update(overrides)
    return Namespace(**values)


def make_count_zone():
    return ZoneConfig(
        zone_id="zone-1",
        camera_id="cam-01",
        name="Restricted",
        geometry=PolygonGeometry(points=[(0, 0), (4, 0), (4, 4), (0, 4)]),
        rule_type=RuleType.ZONE_ENTRY,
    )


def test_worker_saves_snapshot_for_events_when_enabled(monkeypatch, tmp_path):
    publisher = FakePublisher("redis://localhost:6379/0")
    patch_worker_pipeline(monkeypatch, publisher)
    args = make_worker_args(snapshots=True, snapshot_dir=tmp_path)

    worker.run_worker(args, "sample.mp4", CameraConfig(rules=[make_count_zone()]), loop=False, retry=False)

    images = list(tmp_path.glob("cam-01/*.jpg"))
    assert len(images) == 1
    event = publisher.frames[0][1].events[0]
    assert event.payload.metadata["snapshot_path"] == images[0].relative_to(tmp_path).as_posix()


def test_worker_does_not_save_snapshots_when_disabled(monkeypatch, tmp_path):
    publisher = FakePublisher("redis://localhost:6379/0")
    patch_worker_pipeline(monkeypatch, publisher)
    args = make_worker_args(snapshots=False, snapshot_dir=tmp_path)

    worker.run_worker(args, "sample.mp4", CameraConfig(rules=[make_count_zone()]), loop=False, retry=False)

    assert list(tmp_path.glob("**/*.jpg")) == []
    assert publisher.frames[0][1].events[0].payload.metadata == {}


def test_worker_posts_minute_aggregates_to_backend(monkeypatch):
    publisher = FakePublisher("redis://localhost:6379/0")
    patch_worker_pipeline(monkeypatch, publisher)
    posted = []

    class FakeBackendClient:
        def __init__(self, base_url, token):
            posted.append((base_url, token))

        def post_aggregate(self, payload):
            posted.append(payload)

    monkeypatch.setattr(worker, "BackendClient", FakeBackendClient)
    config = CameraConfig(
        rules=[make_count_zone()],
        backend_url="http://backend.test",
        token="token-1",
    )

    worker.run_worker(make_worker_args(), "sample.mp4", config, loop=False, retry=False)

    assert posted[0] == ("http://backend.test", "token-1")
    aggregates = [item for item in posted if isinstance(item, dict)]
    metrics = {item["metric_name"] for item in aggregates}
    assert "zone_zone-1_class_0_count" in metrics
    assert "person_count" in metrics
    assert "event_count" in metrics
    values = {item["metric_name"]: item["value"] for item in aggregates}
    assert values["person_count"] == 1
    assert values["event_count"] == 1
    assert all(item["granularity"] == "minute" for item in aggregates)
    assert all(item["camera_id"] == "cam-01" for item in aggregates)
