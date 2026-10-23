import json
import subprocess

from cv_worker.redis_worker_agent import RedisWorkerAgent


class FakeRedis:
    def __init__(self):
        self.messages = []

    def publish(self, channel, message):
        self.messages.append((channel, json.loads(message)))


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
