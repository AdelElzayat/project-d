"""Redis Pub/Sub supervisor that starts at most one worker process per camera."""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


FLAG_PATTERN = re.compile(r"['\"](--[a-zA-Z0-9][a-zA-Z0-9-]*)['\"]")
CAMERA_FLAGS = ("--camera-id", "--camera")
SOURCE_FLAGS = ("--source",)
MODEL_FLAGS = ("--model", "--model-path", "--weights")
CONFIDENCE_FLAGS = ("--confidence", "--conf")
REDIS_FLAGS = ("--redis-url",)
PORT_FLAGS = ("--port",)
HOST_FLAGS = ("--host",)


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._") or "camera"


def _read_flags(worker_script: Path) -> set[str]:
    try:
        source = worker_script.read_text(encoding="utf-8")
    except OSError as exc:
        raise FileNotFoundError(f"Worker script not found: {worker_script}") from exc
    return set(FLAG_PATTERN.findall(source))


def _pick_flag(available: set[str], candidates: tuple[str, ...]) -> str | None:
    return next((candidate for candidate in candidates if candidate in available), None)


def _port_is_available(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((host, port))
        except OSError:
            return False
    return True


class RedisWorkerAgent:
    def __init__(
        self,
        redis_client: Any,
        project_root: str | Path,
        worker_script: str | Path = "cv_worker/worker.py",
        command_channel: str = "worker:commands",
        status_channel: str = "worker:status",
        redis_url: str = "redis://localhost:6379/0",
        mjpeg_host: str = "127.0.0.1",
        port_start: int = 8765,
        stop_timeout: float = 5.0,
        popen_factory: Callable[..., Any] = subprocess.Popen,
    ) -> None:
        self.redis = redis_client
        self.project_root = Path(project_root).resolve()
        script_path = Path(worker_script)
        self.worker_script = (self.project_root / script_path).resolve() if not script_path.is_absolute() else script_path
        self.command_channel = command_channel
        self.status_channel = status_channel
        self.redis_url = redis_url
        self.mjpeg_host = mjpeg_host
        self.port_start = port_start
        self.stop_timeout = stop_timeout
        self.popen_factory = popen_factory
        self.flags = _read_flags(self.worker_script)
        self.workers: dict[str, dict[str, Any]] = {}
        self.running = True

    def _publish_status(self, camera_id: str | None, status: str, **details: Any) -> None:
        message = {"status": status, "camera_id": camera_id, "timestamp": _utc_timestamp(), **details}
        try:
            self.redis.publish(self.status_channel, json.dumps(message, default=str))
        except Exception:
            logging.exception("Failed to publish worker status: %s", message)

    def _allocate_port(self) -> int:
        occupied = {
            worker["port"]
            for worker in self.workers.values()
            if worker.get("port") is not None and worker["process"].poll() is None
        }
        for port in range(self.port_start, min(self.port_start + 1000, 65536)):
            if port not in occupied and _port_is_available(port, self.mjpeg_host):
                return port
        raise RuntimeError("Could not allocate an available MJPEG port for this camera")

    def _build_command(self, camera_id: str, source: str, options: dict[str, Any], port: int | None) -> list[str]:
        command = [sys.executable, "-u", str(self.worker_script)]
        source_flag = _pick_flag(self.flags, SOURCE_FLAGS)
        camera_flag = _pick_flag(self.flags, CAMERA_FLAGS)
        if source_flag is None:
            raise RuntimeError("cv_worker/worker.py must expose a --source argument")
        if camera_flag is None:
            raise RuntimeError("cv_worker/worker.py must expose --camera-id or --camera to tag each camera pipeline")

        command.extend([source_flag, source, camera_flag, camera_id])
        model_flag = _pick_flag(self.flags, MODEL_FLAGS)
        confidence_flag = _pick_flag(self.flags, CONFIDENCE_FLAGS)
        redis_flag = _pick_flag(self.flags, REDIS_FLAGS)
        host_flag = _pick_flag(self.flags, HOST_FLAGS)
        port_flag = _pick_flag(self.flags, PORT_FLAGS)

        if options.get("model") is not None:
            if model_flag is None:
                raise RuntimeError("A model was supplied, but worker.py has no --model/--model-path/--weights argument")
            command.extend([model_flag, str(options["model"])])
        if options.get("device") is not None and "--device" in self.flags:
            command.extend(["--device", str(options["device"])])
        if options.get("confidence") is not None and confidence_flag:
            command.extend([confidence_flag, str(options["confidence"])])
        if options.get("max_frames") is not None and "--max-frames" in self.flags:
            command.extend(["--max-frames", str(options["max_frames"])])
        if redis_flag:
            command.extend([redis_flag, str(options.get("redis_url", self.redis_url))])
        if host_flag:
            command.extend([host_flag, str(options.get("mjpeg_host", self.mjpeg_host))])
        if port is not None:
            if port_flag is None:
                if any(worker["process"].poll() is None for worker in self.workers.values()):
                    raise RuntimeError("worker.py must expose --port to run multiple camera streams simultaneously")
            else:
                command.extend([port_flag, str(port)])
        return command

    def start_camera(self, message: dict[str, Any]) -> None:
        camera_id_value = message.get("camera_id", message.get("cameraId"))
        camera_id = str(camera_id_value).strip() if camera_id_value is not None else ""
        source_value = message.get("source", message.get("video_source"))
        source = str(source_value).strip() if source_value is not None else ""
        if not camera_id:
            raise ValueError("start command requires a non-empty camera_id")
        if not source:
            raise ValueError("start command requires a source, e.g. a video path, RTSP URL, or camera index")

        options = message.get("options") or {}
        if not isinstance(options, dict):
            raise ValueError("options must be a JSON object")
        existing = self.workers.get(camera_id)
        if existing and existing["process"].poll() is None:
            if not message.get("restart", False):
                self._publish_status(camera_id, "already_running", pid=existing["process"].pid, source=existing["source"], port=existing.get("port"))
                return
            self.stop_camera(camera_id, reason="restart")

        port_flag = _pick_flag(self.flags, PORT_FLAGS)
        active_workers = [worker for worker in self.workers.values() if worker["process"].poll() is None]
        if port_flag is None and active_workers:
            raise RuntimeError("worker.py must expose --port to run multiple camera streams simultaneously")
        port = self._allocate_port() if port_flag else None
        command = self._build_command(camera_id, source, options, port)
        log_dir = self.project_root / "cv_worker" / "outputs" / "agent_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"{_safe_name(camera_id)}.log"
        environment = os.environ.copy()
        environment["REDIS_URL"] = str(options.get("redis_url", self.redis_url))
        environment["CAMERA_ID"] = camera_id
        environment["VIDEO_SOURCE"] = source
        if port is not None:
            environment["MJPEG_PORT"] = str(port)

        with log_path.open("ab") as log_file:
            process = self.popen_factory(
                command,
                cwd=str(self.project_root),
                stdout=log_file,
                stderr=subprocess.STDOUT,
                env=environment,
            )

        self.workers[camera_id] = {
            "process": process,
            "source": source,
            "port": port,
            "log_path": str(log_path),
            "command": command,
            "started_at": _utc_timestamp(),
        }
        self._publish_status(camera_id, "started", pid=process.pid, source=source, port=port, log_path=str(log_path), command=command)
        logging.info("Started camera=%s pid=%s source=%s port=%s", camera_id, process.pid, source, port)

    def stop_camera(self, camera_id: str, reason: str = "command") -> None:
        worker = self.workers.get(camera_id)
        if not worker:
            self._publish_status(camera_id, "not_running", reason=reason)
            return

        process = worker["process"]
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=self.stop_timeout)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=self.stop_timeout)
        return_code = process.poll()
        self.workers.pop(camera_id, None)
        self._publish_status(camera_id, "stopped", return_code=return_code, reason=reason, log_path=worker["log_path"])
        logging.info("Stopped camera=%s return_code=%s", camera_id, return_code)

    def handle_command(self, command: dict[str, Any]) -> None:
        if not isinstance(command, dict):
            raise ValueError("Redis command must be a JSON object")
        action = str(command.get("action", command.get("command", ""))).strip().lower()
        camera_id_value = command.get("camera_id", command.get("cameraId"))
        camera_id = str(camera_id_value).strip() if camera_id_value is not None else ""
        if action in {"start", "start_camera"}:
            self.start_camera(command)
        elif action in {"stop", "stop_camera"}:
            if not camera_id:
                raise ValueError("stop command requires a non-empty camera_id")
            self.stop_camera(camera_id)
        elif action in {"stop_all", "shutdown"}:
            self.stop_all()
        else:
            raise ValueError(f"Unknown action: {action or '<empty>'}")

    def poll_workers(self) -> None:
        for camera_id, worker in list(self.workers.items()):
            return_code = worker["process"].poll()
            if return_code is not None:
                self.workers.pop(camera_id, None)
                self._publish_status(
                    camera_id,
                    "exited",
                    return_code=return_code,
                    source=worker["source"],
                    port=worker.get("port"),
                    log_path=worker["log_path"],
                )
                logging.warning("Camera pipeline exited: camera=%s return_code=%s", camera_id, return_code)

    def stop_all(self) -> None:
        for camera_id in list(self.workers):
            self.stop_camera(camera_id, reason="agent_shutdown")

    def run(self) -> None:
        pubsub = self.redis.pubsub(ignore_subscribe_messages=True)
        pubsub.subscribe(self.command_channel)
        logging.info("Listening for Redis commands on %s", self.command_channel)
        try:
            while self.running:
                self.poll_workers()
                item = pubsub.get_message(timeout=1.0)
                if not item or item.get("type") != "message":
                    continue
                raw = item.get("data")
                try:
                    if isinstance(raw, bytes):
                        raw = raw.decode("utf-8")
                    command = json.loads(raw) if isinstance(raw, str) else raw
                    self.handle_command(command)
                except Exception as exc:
                    logging.exception("Rejected Redis worker command")
                    camera_id = None
                    if isinstance(locals().get("command"), dict):
                        camera_id = command.get("camera_id")
                    self._publish_status(camera_id, "error", error=str(exc))
        finally:
            self.stop_all()
            try:
                pubsub.close()
            except Exception:
                logging.debug("PubSub client did not expose close()", exc_info=True)

    def shutdown(self, *_: Any) -> None:
        self.running = False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Redis start/stop supervisor for per-camera CV pipelines")
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--worker-script", default="cv_worker/worker.py")
    parser.add_argument("--redis-url", default=os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    parser.add_argument("--command-channel", default=os.getenv("WORKER_COMMAND_CHANNEL", "worker:commands"))
    parser.add_argument("--status-channel", default=os.getenv("WORKER_STATUS_CHANNEL", "worker:status"))
    parser.add_argument("--mjpeg-host", default=os.getenv("MJPEG_HOST", "127.0.0.1"))
    parser.add_argument("--port-start", type=int, default=int(os.getenv("MJPEG_PORT_START", "8765")))
    parser.add_argument("--stop-timeout", type=float, default=5.0)
    parser.add_argument("--verbose", action="store_true")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    try:
        import redis
    except ImportError as exc:
        raise SystemExit("The redis package is required. Install cv_worker/requirements.txt first.") from exc

    client = redis.Redis.from_url(args.redis_url, decode_responses=True)
    client.ping()
    agent = RedisWorkerAgent(
        redis_client=client,
        project_root=args.project_root,
        worker_script=args.worker_script,
        command_channel=args.command_channel,
        status_channel=args.status_channel,
        redis_url=args.redis_url,
        mjpeg_host=args.mjpeg_host,
        port_start=args.port_start,
        stop_timeout=args.stop_timeout,
    )
    signal.signal(signal.SIGINT, agent.shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, agent.shutdown)
    try:
        agent.run()
    except KeyboardInterrupt:
        agent.shutdown()
    finally:
        agent.stop_all()
        client.close()


if __name__ == "__main__":
    main()
