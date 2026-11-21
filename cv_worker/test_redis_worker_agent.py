import json
import logging
import subprocess

import pytest

from cv_worker.redis_publisher import heartbeat_key
from cv_worker.redis_worker_agent import RedisWorkerAgent, build_parser


class FakeRedis:
    def __init__(self):
        self.messages = []
        self.values = {}

    def publish(self, channel, message):
        self.messages.append((channel, json.loads(message)))

    def set(self, key, value, ex=None):
        self.values[key] = value

    def get(self, key):
        return self.values.get(key)

    def expire(self, key, ttl):
        return key in self.values

    def delete(self, key):
        self.values.pop(key, None)


class FakeProcess:
    next_pid = 100

    def __init__(self, command, **kwargs):
        self.command = command
        self.kwargs = kwargs
        self.pid = FakeProcess.next_pid
        FakeProcess.next_pid += 1
        self.return_code = None
        self.terminated = False
        self.killed = False

    def poll(self):
        return self.return_code

    def terminate(self):
        self.terminated = True
        self.return_code = -15

    def kill(self):
        self.killed = True
        self.return_code = -9

    def wait(self, timeout=None):
        if self.return_code is None:
            raise subprocess.TimeoutExpired("worker", timeout)
        return self.return_code


def make_agent(tmp_path, **overrides):
    worker = tmp_path / "worker.py"
    worker.write_text(
        "parser.add_argument('--source')\n"
        "parser.add_argument('--camera-id')\n"
        "parser.add_argument('--model')\n"
        "parser.add_argument('--device')\n"
        "parser.add_argument('--confidence')\n"
        "parser.add_argument('--redis-url')\n"
        "parser.add_argument('--host')\n"
        "parser.add_argument('--port')\n",
        encoding="utf-8",
    )
    for name in ("sample.mp4", "one.mp4", "two.mp4"):
        (tmp_path / name).write_bytes(b"")
    redis = FakeRedis()
    started = []

    def fake_popen(command, **kwargs):
        process = FakeProcess(command, **kwargs)
        started.append(process)
        return process

    settings = {
        "redis_client": redis,
        "project_root": tmp_path,
        "worker_script": worker,
        "redis_url": "redis://localhost:6379/0",
        "port_start": 18765,
        "popen_factory": fake_popen,
    }
    settings.update(overrides)
    agent = RedisWorkerAgent(**settings)
    return agent, redis, started


def test_start_is_idempotent_and_stop_terminates_child(tmp_path):
    agent, redis, started = make_agent(tmp_path)
    command = {"action": "start", "camera_id": "camera-1", "source": "sample.mp4"}

    agent.handle_command(command)
    agent.handle_command(command)
    assert len(started) == 1
    assert "--camera-id" in started[0].command
    assert "camera-1" in started[0].command
    assert any(message[1]["status"] == "already_running" for message in redis.messages)

    agent.handle_command({"action": "stop", "camera_id": "camera-1"})
    assert started[0].terminated
    assert "camera-1" not in agent.workers
    assert redis.messages[-1][1]["status"] == "stopped"
    assert redis.values == {}


def test_start_assigns_different_ports_per_camera(tmp_path):
    agent, _, started = make_agent(tmp_path)
    agent.handle_command({"action": "start", "camera_id": "camera-1", "source": "one.mp4"})
    agent.handle_command({"action": "start", "camera_id": "camera-2", "source": "two.mp4"})
    commands = [process.command for process in started]
    first_port = commands[0][commands[0].index("--port") + 1]
    second_port = commands[1][commands[1].index("--port") + 1]
    assert first_port != second_port


def test_two_camera_instances_have_independent_registry_and_status(tmp_path):
    agent, redis, _ = make_agent(tmp_path)
    agent.handle_command({"action": "start", "camera_id": "camera-1", "source": "one.mp4"})
    agent.handle_command({"action": "start", "camera_id": "camera-2", "source": "two.mp4"})

    assert set(agent.workers) == {"camera-1", "camera-2"}
    assert "worker:running:camera-1" in redis.values
    assert "worker:running:camera-2" in redis.values

    agent.handle_command({"action": "status"})
    status = redis.messages[-1][1]
    assert status["status"] == "running_cameras"
    assert {entry["camera_id"] for entry in status["cameras"]} == {
        "camera-1",
        "camera-2",
    }
    ports = [entry["port"] for entry in status["cameras"]]
    assert len(set(ports)) == 2


def test_start_requires_camera_and_source(tmp_path):
    agent, _, _ = make_agent(tmp_path)
    try:
        agent.handle_command({"action": "start", "source": "one.mp4"})
    except ValueError as exc:
        assert "camera_id" in str(exc)
    else:
        raise AssertionError("Expected missing camera_id to be rejected")

    try:
        agent.handle_command({"action": "start", "camera_id": "camera-1"})
    except ValueError as exc:
        assert "source" in str(exc)
    else:
        raise AssertionError("Expected missing source to be rejected")


def test_command_always_ends_playback_and_uses_tracker_options(tmp_path):
    agent, _, started = make_agent(tmp_path)
    agent.handle_command(
        {
            "action": "start",
            "camera_id": "camera-1",
            "source": "one.mp4",
            "options": {"track_thresh": 0.6, "max_frames": 50},
        }
    )
    command = started[0].command
    assert "--exit-on-end" in command
    assert command[command.index("--max-frames") + 1] == "50"
    assert command[command.index("--track-thresh") + 1] == "0.6"
    assert command[command.index("--source") + 1] == str(tmp_path / "one.mp4")


def test_unknown_source_is_rejected_before_spawn(tmp_path):
    agent, _, started = make_agent(tmp_path)
    try:
        agent.handle_command(
            {"action": "start", "camera_id": "camera-1", "source": "missing.mp4"}
        )
    except ValueError as exc:
        assert "Source not found" in str(exc)
    else:
        raise AssertionError("Expected a missing source to be rejected")
    assert started == []


def test_registry_blocks_a_second_pipeline_for_the_same_camera(tmp_path):
    agent, redis, started = make_agent(tmp_path)
    redis.values["worker:running:camera-1"] = json.dumps(
        {"pid": 999, "port": 18800, "source": "rtsp://user:secret@host/stream"}
    )

    agent.handle_command(
        {"action": "start", "camera_id": "camera-1", "source": "one.mp4"}
    )
    assert started == []
    message = redis.messages[-1][1]
    assert message["status"] == "already_running"
    assert message["external"] is True


def test_status_reports_running_cameras_without_credentials(tmp_path):
    agent, redis, _ = make_agent(tmp_path)
    agent.handle_command(
        {
            "action": "start",
            "camera_id": "camera-1",
            "source": "rtsp://user:secret@host/stream",
        }
    )
    agent.handle_command({"action": "status"})
    message = redis.messages[-1][1]
    assert message["status"] == "running_cameras"
    assert "secret" not in json.dumps(message)


def test_start_masks_camera_credentials_in_logs(tmp_path, caplog):
    agent, _, _ = make_agent(tmp_path)
    source = "rtsp://user:secret@host/stream"

    with caplog.at_level(logging.INFO, logger="cv_worker.redis_worker_agent"):
        agent.handle_command(
            {"action": "start", "camera_id": "camera-1", "source": source}
        )

    assert "secret" not in caplog.text
    assert "rtsp://user:***@host/stream" in caplog.text


def test_status_reports_mjpeg_url_and_latency_metrics(tmp_path):
    agent, redis, _ = make_agent(tmp_path)
    agent.handle_command(
        {"action": "start", "camera_id": "camera-1", "source": "one.mp4"}
    )
    redis.values[heartbeat_key("camera-1")] = json.dumps(
        {
            "payload": {
                "fps": 12.5,
                "frame_latency_ms": 40.0,
                "queue_delay_ms": 30.0,
                "dropped_frames": 2,
            }
        }
    )

    agent.handle_command({"action": "status"})
    message = redis.messages[-1][1]
    assert message["status"] == "running_cameras"
    camera = message["cameras"][0]
    assert camera["mjpeg_url"] == "http://127.0.0.1:18765/stream.mjpg"
    assert camera["fps"] == 12.5
    assert camera["frame_latency_ms"] == 40.0
    assert camera["queue_delay_ms"] == 30.0
    assert camera["dropped_frames"] == 2


def test_start_passes_latency_and_quality_options(tmp_path):
    agent, _, started = make_agent(tmp_path)
    agent.handle_command(
        {
            "action": "start",
            "camera_id": "camera-1",
            "source": "one.mp4",
            "options": {"frame_queue_size": 1, "jpeg_quality": 70},
        }
    )
    command = started[0].command
    assert command[command.index("--frame-queue-size") + 1] == "1"
    assert command[command.index("--jpeg-quality") + 1] == "70"


def test_camera_quality_and_detection_options_are_forwarded(tmp_path):
    agent, _, started = make_agent(tmp_path)
    agent.handle_command(
        {
            "action": "start",
            "camera_id": "camera-1",
            "source": "one.mp4",
            "options": {
                "frame_skip": 2,
                "resolution": "1280x720",
                "model_size": "s",
                "classes": [0, 2],
            },
        }
    )
    command = started[0].command
    assert command[command.index("--frame-skip") + 1] == "2"
    assert command[command.index("--resolution") + 1] == "1280x720"
    assert command[command.index("--model-size") + 1] == "s"
    assert command[command.index("--classes") + 1] == "0,2"


def test_speed_calibration_and_camera_options_are_forwarded(tmp_path):
    agent, _, started = make_agent(tmp_path)
    calibration = tmp_path / "calibration.json"

    agent.handle_command(
        {
            "action": "start",
            "camera_id": "camera-1",
            "source": "one.mp4",
            "options": {
                "speed_calibration": calibration,
                "crop": (10, 20, 100, 50),
                "inference_size": 320,
                "max_frames": 300,
                "show": True,
                "open_browser": True,
            },
        }
    )

    command = started[0].command
    assert command[command.index("--speed-calibration") + 1] == str(calibration)
    assert command[command.index("--crop") + 1] == "10,20,100,50"
    assert command[command.index("--inference-size") + 1] == "320"
    assert command[command.index("--max-frames") + 1] == "300"
    assert "--show" in command
    assert "--open-browser" in command

    agent2, _, started2 = make_agent(tmp_path)
    agent2.handle_command(
        {
            "action": "start",
            "camera_id": "camera-2",
            "source": "one.mp4",
            "options": {"speed_calibration": str(calibration), "crop": "1,2,3,4", "show": False},
        }
    )
    command2 = started2[0].command
    assert command2[command2.index("--speed-calibration") + 1] == str(calibration)
    assert command2[command2.index("--crop") + 1] == "1,2,3,4"
    assert "--show" not in command2


@pytest.mark.parametrize("value", ("", "   ", 12, object()))
def test_invalid_speed_calibration_is_rejected_before_spawn(tmp_path, value):
    agent, _, started = make_agent(tmp_path)
    with pytest.raises(TypeError, match="speed_calibration"):
        agent.handle_command(
            {
                "action": "start",
                "camera_id": "camera-1",
                "source": "one.mp4",
                "options": {"speed_calibration": value},
            }
        )
    assert started == []


@pytest.mark.parametrize(
    "options, error",
    (
        ({"crop": (1, 2, 3)}, ValueError),
        ({"crop": ""}, TypeError),
        ({"show": "yes"}, TypeError),
    ),
)
def test_invalid_camera_options_are_rejected_before_spawn(tmp_path, options, error):
    agent, _, started = make_agent(tmp_path)
    with pytest.raises(error):
        agent.handle_command(
            {
                "action": "start",
                "camera_id": "camera-1",
                "source": "one.mp4",
                "options": options,
            }
        )
    assert started == []


def test_invalid_frame_skip_is_rejected_before_spawn(tmp_path):
    agent, _, started = make_agent(tmp_path)
    with pytest.raises(ValueError, match="frame_skip"):
        agent.handle_command(
            {
                "action": "start",
                "camera_id": "camera-1",
                "source": "one.mp4",
                "options": {"frame_skip": -1},
            }
        )
    assert started == []


def test_restart_replaces_the_existing_pipeline(tmp_path):
    agent, _, started = make_agent(tmp_path)
    command = {"action": "start", "camera_id": "camera-1", "source": "one.mp4"}
    agent.handle_command(command)
    agent.handle_command({**command, "restart": True})
    assert len(started) == 2
    assert started[0].terminated
    assert started[1].poll() is None


def test_public_host_is_used_for_advertised_mjpeg_url(tmp_path):
    agent, redis, _ = make_agent(tmp_path, mjpeg_public_host="public.test")
    agent.handle_command(
        {"action": "start", "camera_id": "camera-1", "source": "one.mp4"}
    )
    agent.handle_command({"action": "status"})

    assert redis.messages[-1][1]["cameras"][0]["mjpeg_url"] == (
        "http://public.test:18765/stream.mjpg"
    )


def test_agent_parser_reads_public_host_from_env(monkeypatch):
    monkeypatch.setenv("MJPEG_PUBLIC_HOST", "public.from.env")
    assert build_parser().parse_args([]).mjpeg_public_host == "public.from.env"


def test_snapshot_and_aggregate_options_are_forwarded_to_worker(tmp_path):
    agent, redis, started = make_agent(tmp_path)
    snapshot_dir = str(tmp_path / "snaps")
    agent.handle_command(
        {
            "action": "start",
            "camera_id": "camera-1",
            "source": "one.mp4",
            "options": {
                "snapshots": True,
                "snapshot_dir": snapshot_dir,
                "backend_url": "http://backend.test",
                "token": "token-1",
                "mjpeg_public_host": "camera.example.test",
            },
        }
    )

    command = started[0].command
    assert "--snapshots" in command
    assert "--no-snapshots" not in command
    assert command[command.index("--snapshot-dir") + 1] == snapshot_dir
    assert command[command.index("--backend-url") + 1] == "http://backend.test"
    assert command[command.index("--mjpeg-public-host") + 1] == "camera.example.test"
    assert started[0].kwargs["env"]["WORKER_TOKEN"] == "token-1"
    assert redis.messages[-1][1]["mjpeg_url"] == (
        "http://camera.example.test:18765/stream.mjpg"
    )


def test_no_snapshots_option_is_forwarded(tmp_path):
    agent, _, started = make_agent(tmp_path)
    agent.handle_command(
        {
            "action": "start",
            "camera_id": "camera-1",
            "source": "one.mp4",
            "options": {"snapshots": False},
        }
    )
    command = started[0].command
    assert "--no-snapshots" in command
    assert "--snapshots" not in command


@pytest.mark.parametrize(
    "options",
    (
        {"snapshots": "yes"},
        {"snapshot_dir": 12},
        {"backend_url": 12},
        {"mjpeg_public_host": 12},
        {"token": 12},
    ),
)
def test_malformed_options_are_rejected_before_spawn(tmp_path, options):
    agent, _, started = make_agent(tmp_path)
    with pytest.raises(TypeError):
        agent.handle_command(
            {
                "action": "start",
                "camera_id": "camera-1",
                "source": "one.mp4",
                "options": options,
            }
        )
    assert started == []


def test_registry_uses_raw_camera_id_key_too(tmp_path):
    agent, redis, _ = make_agent(tmp_path)
    camera_id = "cam 01/entrance"
    owner = json.dumps({"pid": 999, "port": 18800})

    agent.handle_command(
        {"action": "start", "camera_id": camera_id, "source": "one.mp4"}
    )
    raw_key = f"worker:running:{camera_id}"
    safe_key = "worker:running:cam_01_entrance"
    assert raw_key in redis.values
    assert safe_key in redis.values
    assert json.loads(redis.values[raw_key])["mjpeg_url"] == (
        "http://127.0.0.1:18765/stream.mjpg"
    )

    agent.handle_command({"action": "stop", "camera_id": camera_id})
    assert raw_key not in redis.values
    assert safe_key not in redis.values

    redis.values[raw_key] = owner
    agent.handle_command(
        {"action": "start", "camera_id": camera_id, "source": "one.mp4"}
    )
    assert redis.messages[-1][1]["status"] == "already_running"
    assert redis.messages[-1][1]["external"] is True
