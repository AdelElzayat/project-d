import json
import logging
import subprocess

from cv_worker.redis_publisher import heartbeat_key
from cv_worker.redis_worker_agent import RedisWorkerAgent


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


def make_agent(tmp_path):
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

    agent = RedisWorkerAgent(
        redis_client=redis,
        project_root=tmp_path,
        worker_script=worker,
        redis_url="redis://localhost:6379/0",
        port_start=18765,
        popen_factory=fake_popen,
    )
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


def test_restart_replaces_the_existing_pipeline(tmp_path):
    agent, _, started = make_agent(tmp_path)
    command = {"action": "start", "camera_id": "camera-1", "source": "one.mp4"}
    agent.handle_command(command)
    agent.handle_command({**command, "restart": True})
    assert len(started) == 2
    assert started[0].terminated
    assert started[1].poll() is None
