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
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from redis.exceptions import RedisError

from cv_worker.redis_publisher import heartbeat_key
from cv_worker.worker_cli import available_flags

logger = logging.getLogger(__name__)

DEFAULT_MAX_LOG_BYTES = 5 * 1024 * 1024
RECONNECT_DELAY_SECONDS = 2.0
REGISTRY_TTL_SECONDS = 60


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._") or "camera"


def _redact(value: str) -> str:
    return re.sub(r"(://[^:/@\s]+:)[^@\s]+@", r"\1***@", value)


def _resolve_script(project_root: Path, worker_script: str | Path) -> Path:
    path = Path(worker_script)
    resolved = path if path.is_absolute() else project_root / path
    if not resolved.is_file():
        raise FileNotFoundError(f"Worker script not found: {resolved}")
    return resolved.resolve()


def _port_is_available(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((host, port))
        except OSError:
            return False
    return True


def _open_log(path: Path) -> Any:
    if path.exists() and path.stat().st_size > DEFAULT_MAX_LOG_BYTES:
        rotated = path.with_suffix(path.suffix + ".1")
        try:
            path.replace(rotated)
        except OSError:
            logger.debug("Could not rotate log file: %s", path, exc_info=True)
    return path.open("ab")


def _path_option(value: Any, name: str) -> str:
    """Normalize a path-like worker option without touching the filesystem."""

    if isinstance(value, Path):
        value = str(value)
    if not isinstance(value, str) or not value.strip():
        raise TypeError(f"{name} must be a nonempty string or Path")
    return value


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
        mjpeg_public_host: str | None = None,
        port_start: int = 8765,
        stop_timeout: float = 5.0,
        popen_factory: Callable[..., Any] = subprocess.Popen,
    ) -> None:
        self.redis = redis_client
        self.project_root = Path(project_root).resolve()
        self.worker_script = _resolve_script(self.project_root, worker_script)
        self.command_channel = command_channel
        self.status_channel = status_channel
        self.redis_url = redis_url
        self.mjpeg_host = mjpeg_host
        self.mjpeg_public_host = (
            mjpeg_public_host
            if mjpeg_public_host is not None
            else os.getenv("MJPEG_PUBLIC_HOST")
        )
        self.port_start = port_start
        self.stop_timeout = stop_timeout
        self.popen_factory = popen_factory
        self.flags = available_flags()
        self.workers: dict[str, dict[str, Any]] = {}
        self.running = True

    def _publish_status(
        self, camera_id: str | None, status: str, **details: Any
    ) -> None:
        message = {
            "status": status,
            "camera_id": camera_id,
            "timestamp": _utc_timestamp(),
            **details,
        }
        try:
            self.redis.publish(self.status_channel, json.dumps(message, default=str))
        except Exception:
            logger.exception("Failed to publish worker status: %s", message)

    def _registry_key(self, camera_id: str) -> str:
        return f"worker:running:{_safe_name(camera_id)}"

    def _registry_keys(self, camera_id: str) -> list[str]:
        """Return both the safe and raw registry keys for a camera.

        The backend looks up the raw camera ID, while older agent versions
        registered a sanitized name. Writing and reading both keys keeps those
        lookups (and cleanups) in sync.
        """
        return list(
            dict.fromkeys(
                (
                    self._registry_key(camera_id),
                    f"worker:running:{camera_id}",
                )
            )
        )

    def _mjpeg_url(self, port: int | None, host: str | None = None) -> str | None:
        if port is None:
            return None
        public_host = host if host is not None else self.mjpeg_public_host
        if public_host:
            advertised_host = str(public_host).strip()
        elif self.mjpeg_host in {"0.0.0.0", "::"}:
            advertised_host = "127.0.0.1"
        else:
            advertised_host = self.mjpeg_host
        return f"http://{advertised_host}:{port}/stream.mjpg"

    def _worker_mjpeg_url(self, worker: dict[str, Any]) -> str | None:
        return self._mjpeg_url(
            worker.get("port"), host=worker.get("mjpeg_public_host")
        )

    def _camera_metrics(self, camera_id: str) -> dict[str, Any]:
        try:
            raw = self.redis.get(heartbeat_key(camera_id))
        except (AttributeError, RedisError, OSError):
            return {}
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        if not isinstance(raw, str):
            return {}
        try:
            payload = json.loads(raw).get("payload", {})
        except (AttributeError, TypeError, ValueError):
            return {}
        if not isinstance(payload, dict):
            return {}
        keys = ("fps", "frame_latency_ms", "queue_delay_ms", "dropped_frames")
        return {key: payload[key] for key in keys if key in payload}

    def _register(self, camera_id: str, details: dict[str, Any]) -> None:
        payload = json.dumps(details, default=str)
        for key in self._registry_keys(camera_id):
            try:
                self.redis.set(key, payload, ex=REGISTRY_TTL_SECONDS)
            except Exception:
                logger.debug("Could not register camera %s", camera_id, exc_info=True)

    def _refresh_registry(self) -> None:
        for camera_id in list(self.workers):
            for key in self._registry_keys(camera_id):
                try:
                    self.redis.expire(key, REGISTRY_TTL_SECONDS)
                except Exception:
                    logger.debug(
                        "Could not refresh camera %s", camera_id, exc_info=True
                    )

    def _unregister(self, camera_id: str) -> None:
        for key in self._registry_keys(camera_id):
            try:
                self.redis.delete(key)
            except Exception:
                logger.debug("Could not unregister camera %s", camera_id, exc_info=True)

    def _registry_owner(self, camera_id: str) -> dict[str, Any] | None:
        for key in self._registry_keys(camera_id):
            try:
                raw = self.redis.get(key)
            except (AttributeError, RedisError, OSError):
                continue
            if not raw:
                continue
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            try:
                return json.loads(raw)
            except (TypeError, ValueError):
                return {"raw": raw}
        return None

    def _resolve_source(self, source: str) -> str:
        if "://" in source or source.isdigit():
            return source
        path = Path(source)
        if not path.is_absolute():
            path = self.project_root / path
        if not path.is_file():
            raise ValueError(f"Source not found: {source}")
        return str(path)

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

    def _build_command(
        self,
        camera_id: str,
        source: str,
        options: dict[str, Any],
        port: int,
    ) -> list[str]:
        required = {"--source", "--camera-id", "--port", "--exit-on-end"}
        missing = sorted(required - self.flags)
        if missing:
            raise RuntimeError(
                "worker.py CLI is missing required arguments: " + ", ".join(missing)
            )

        command = [
            sys.executable,
            "-u",
            str(self.worker_script),
            "--source",
            source,
            "--camera-id",
            camera_id,
            "--redis-url",
            str(options.get("redis_url", self.redis_url)),
            "--host",
            str(options.get("mjpeg_host", self.mjpeg_host)),
            "--port",
            str(port),
            "--max-frames",
            str(options.get("max_frames", 0)),
            "--exit-on-end",
        ]

        if options.get("model") is not None:
            command.extend(["--model", str(options["model"])])
        if options.get("device") is not None:
            command.extend(["--device", str(options["device"])])
        if options.get("confidence") is not None:
            command.extend(["--confidence", str(options["confidence"])])

        frame_skip = options.get("frame_skip")
        if frame_skip is not None and (
            not isinstance(frame_skip, int)
            or isinstance(frame_skip, bool)
            or frame_skip < 0
        ):
            raise ValueError("frame_skip must be a nonnegative integer")

        for option, flag in (
            ("frame_queue_size", "--frame-queue-size"),
            ("jpeg_quality", "--jpeg-quality"),
            ("frame_skip", "--frame-skip"),
        ):
            if options.get(option) is not None:
                if flag not in self.flags:
                    raise RuntimeError(f"worker.py CLI is missing {flag}")
                command.extend([flag, str(options[option])])

        classes = options.get("classes")
        if classes is not None:
            if isinstance(classes, (list, tuple)):
                classes = ",".join(str(item) for item in classes)
            command.extend(["--classes", str(classes)])

        resolution = options.get("resolution")
        if resolution is not None:
            if isinstance(resolution, (list, tuple)):
                if len(resolution) != 2:
                    raise ValueError("resolution must be WIDTHxHEIGHT")
                resolution = f"{resolution[0]}x{resolution[1]}"
            if not isinstance(resolution, str):
                raise TypeError("resolution must be a string")
            if "--resolution" not in self.flags:
                raise RuntimeError("worker.py CLI is missing --resolution")
            command.extend(["--resolution", resolution])

        model_size = options.get("model_size")
        if model_size is not None:
            if "--model-size" not in self.flags:
                raise RuntimeError("worker.py CLI is missing --model-size")
            command.extend(["--model-size", str(model_size)])

        speed_calibration = options.get("speed_calibration")
        if speed_calibration is not None:
            if "--speed-calibration" not in self.flags:
                raise RuntimeError("worker.py CLI is missing --speed-calibration")
            command.extend(
                ["--speed-calibration", _path_option(speed_calibration, "speed_calibration")]
            )

        crop = options.get("crop")
        if crop is not None:
            if isinstance(crop, (list, tuple)):
                if len(crop) != 4:
                    raise ValueError("crop must be x,y,width,height")
                crop = ",".join(str(part) for part in crop)
            if not isinstance(crop, str) or not crop.strip():
                raise TypeError("crop must be a nonempty string")
            if "--crop" not in self.flags:
                raise RuntimeError("worker.py CLI is missing --crop")
            command.extend(["--crop", crop])

        inference_size = options.get("inference_size")
        if inference_size is not None:
            if "--inference-size" not in self.flags:
                raise RuntimeError("worker.py CLI is missing --inference-size")
            command.extend(["--inference-size", str(inference_size)])

        for option, flag in (("show", "--show"), ("open_browser", "--open-browser")):
            value = options.get(option)
            if value is None:
                continue
            if not isinstance(value, bool):
                raise TypeError(f"{option} must be a boolean")
            if value:
                if flag not in self.flags:
                    raise RuntimeError(f"worker.py CLI is missing {flag}")
                command.append(flag)

        for option, flag in (
            ("track_thresh", "--track-thresh"),
            ("low_thresh", "--low-thresh"),
            ("match_thresh", "--match-thresh"),
            ("max_time_lost", "--max-time-lost"),
        ):
            if options.get(option) is not None:
                command.extend([flag, str(options[option])])

        for option, flag in (
            ("mjpeg_public_host", "--mjpeg-public-host"),
            ("snapshot_dir", "--snapshot-dir"),
            ("backend_url", "--backend-url"),
        ):
            value = options.get(option)
            if value is None:
                continue
            if not isinstance(value, str):
                raise TypeError(f"{option} must be a string")
            if flag not in self.flags:
                raise RuntimeError(f"worker.py CLI is missing {flag}")
            command.extend([flag, value])

        snapshots = options.get("snapshots")
        if snapshots is not None:
            if not isinstance(snapshots, bool):
                raise TypeError("snapshots must be a boolean")
            flag = "--snapshots" if snapshots else "--no-snapshots"
            if flag not in self.flags:
                raise RuntimeError(f"worker.py CLI is missing {flag}")
            command.append(flag)

        return command

    def _signal_worker(self, worker: dict[str, Any], sig: int) -> None:
        process = worker["process"]
        pid = worker.get("pid")

        if (
            worker.get("session_started")
            and isinstance(process, subprocess.Popen)
            and isinstance(pid, int)
        ):
            try:
                if os.getpgid(pid) == pid:
                    os.killpg(pid, sig)
                    return
            except OSError:
                logger.debug("Process group %s is gone", pid, exc_info=True)

        if sig == signal.SIGTERM:
            process.terminate()
        else:
            process.kill()

    def start_camera(self, message: dict[str, Any]) -> None:
        camera_id_value = message.get("camera_id", message.get("cameraId"))
        camera_id = str(camera_id_value).strip() if camera_id_value is not None else ""
        source_value = message.get("source", message.get("video_source"))
        source = str(source_value).strip() if source_value is not None else ""
        if not camera_id:
            raise ValueError("start command requires a non-empty camera_id")
        if not source:
            raise ValueError(
                "start command requires a source, e.g. a video path, RTSP URL, or camera index"
            )

        options = message.get("options") or {}
        if not isinstance(options, dict):
            raise TypeError("options must be a JSON object")
        existing = self.workers.get(camera_id)
        if existing and existing["process"].poll() is None:
            if not message.get("restart", False):
                self._publish_status(
                    camera_id,
                    "already_running",
                    pid=existing["process"].pid,
                    source=_redact(existing["source"]),
                    port=existing.get("port"),
                    mjpeg_url=self._worker_mjpeg_url(existing),
                )
                return
            self.stop_camera(camera_id, reason="restart")

        owner = self._registry_owner(camera_id)
        if owner is not None:
            self._publish_status(
                camera_id,
                "already_running",
                external=True,
                owner=owner,
                mjpeg_url=owner.get("mjpeg_url") or self._mjpeg_url(owner.get("port")),
            )
            return

        token = options.get("token")
        if token is not None and not isinstance(token, str):
            raise TypeError("token must be a string")

        resolved_source = self._resolve_source(source)
        port = self._allocate_port()
        command = self._build_command(camera_id, resolved_source, options, port)
        public_host = options.get("mjpeg_public_host")
        mjpeg_url = self._mjpeg_url(port, host=public_host)
        log_dir = self.project_root / "cv_worker" / "outputs" / "agent_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"{_safe_name(camera_id)}.log"
        environment = os.environ.copy()
        environment["REDIS_URL"] = str(options.get("redis_url", self.redis_url))
        environment["CAMERA_ID"] = camera_id
        environment["VIDEO_SOURCE"] = resolved_source
        if token is not None:
            environment["WORKER_TOKEN"] = token

        with _open_log(log_path) as log_file:
            process = self.popen_factory(
                command,
                cwd=str(self.project_root),
                stdout=log_file,
                stderr=subprocess.STDOUT,
                env=environment,
                start_new_session=True,
            )

        self.workers[camera_id] = {
            "process": process,
            "source": resolved_source,
            "port": port,
            "mjpeg_public_host": public_host,
            "log_path": str(log_path),
            "command": command,
            "started_at": _utc_timestamp(),
            "pid": process.pid,
            "session_started": True,
        }
        self._register(
            camera_id,
            {
                "pid": process.pid,
                "port": port,
                "mjpeg_url": mjpeg_url,
                "source": _redact(resolved_source),
                "started_at": self.workers[camera_id]["started_at"],
            },
        )
        self._publish_status(
            camera_id,
            "started",
            pid=process.pid,
            source=_redact(resolved_source),
            port=port,
            mjpeg_url=mjpeg_url,
            log_path=str(log_path),
            command=[_redact(part) for part in command],
        )
        logger.info(
            "Started camera=%s pid=%s source=%s port=%s",
            camera_id,
            process.pid,
            _redact(resolved_source),
            port,
        )

    def stop_camera(self, camera_id: str, reason: str = "command") -> None:
        worker = self.workers.get(camera_id)
        if not worker:
            self._publish_status(camera_id, "not_running", reason=reason)
            return

        process = worker["process"]
        if process.poll() is None:
            self._signal_worker(worker, signal.SIGTERM)
            try:
                process.wait(timeout=self.stop_timeout)
            except subprocess.TimeoutExpired:
                self._signal_worker(worker, signal.SIGKILL)
                process.wait(timeout=self.stop_timeout)
        return_code = process.poll()
        self.workers.pop(camera_id, None)
        self._unregister(camera_id)
        self._publish_status(
            camera_id,
            "stopped",
            return_code=return_code,
            reason=reason,
            log_path=worker["log_path"],
        )
        logger.info("Stopped camera=%s return_code=%s", camera_id, return_code)

    def handle_command(self, command: dict[str, Any]) -> None:
        if not isinstance(command, dict):
            raise TypeError("Redis command must be a JSON object")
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
        elif action in {"status", "list"}:
            self._publish_status(
                camera_id or None,
                "running_cameras",
                cameras=[
                    {
                        "camera_id": running_id,
                        "pid": worker["pid"],
                        "port": worker["port"],
                        "mjpeg_url": self._worker_mjpeg_url(worker),
                        "source": _redact(worker["source"]),
                        "started_at": worker["started_at"],
                        **self._camera_metrics(running_id),
                    }
                    for running_id, worker in self.workers.items()
                ],
            )
        else:
            raise ValueError(f"Unknown action: {action or '<empty>'}")

    def poll_workers(self) -> None:
        self._refresh_registry()

        for camera_id, worker in list(self.workers.items()):
            return_code = worker["process"].poll()
            if return_code is not None:
                self.workers.pop(camera_id, None)
                self._unregister(camera_id)
                self._publish_status(
                    camera_id,
                    "exited",
                    return_code=return_code,
                    source=_redact(worker["source"]),
                    port=worker.get("port"),
                    mjpeg_url=self._worker_mjpeg_url(worker),
                    log_path=worker["log_path"],
                )
                logger.warning(
                    "Camera pipeline exited: camera=%s return_code=%s",
                    camera_id,
                    return_code,
                )

    def stop_all(self) -> None:
        for camera_id in list(self.workers):
            self.stop_camera(camera_id, reason="agent_shutdown")

    def run(self) -> None:
        pubsub: Any = None

        try:
            while self.running:
                try:
                    if pubsub is None:
                        pubsub = self.redis.pubsub(ignore_subscribe_messages=True)
                        pubsub.subscribe(self.command_channel)
                        logger.info(
                            "Listening for Redis commands on %s", self.command_channel
                        )

                    self.poll_workers()
                    item = pubsub.get_message(timeout=1.0)
                    if not item or item.get("type") != "message":
                        continue
                    raw = item.get("data")
                    command: Any = None
                    try:
                        if isinstance(raw, bytes):
                            raw = raw.decode("utf-8")
                        command = json.loads(raw) if isinstance(raw, str) else raw
                        self.handle_command(command)
                    except Exception as exc:
                        logger.exception("Rejected Redis worker command")
                        camera_id = None
                        if isinstance(command, dict):
                            camera_id = command.get(
                                "camera_id", command.get("cameraId")
                            )
                        self._publish_status(camera_id, "error", error=str(exc))
                except RedisError:
                    logger.exception("Lost Redis connection; reconnecting")
                    if pubsub is not None:
                        try:
                            pubsub.close()
                        except Exception:
                            logger.debug(
                                "PubSub client did not expose close()", exc_info=True
                            )
                    pubsub = None
                    time.sleep(RECONNECT_DELAY_SECONDS)
        finally:
            self.stop_all()
            if pubsub is not None:
                try:
                    pubsub.close()
                except Exception:
                    logger.debug(
                        "PubSub client did not expose close()", exc_info=True
                    )

    def shutdown(self, *_: Any) -> None:
        self.running = False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Redis start/stop supervisor for per-camera CV pipelines"
    )
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--worker-script", default="cv_worker/worker.py")
    parser.add_argument(
        "--redis-url",
        default=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    )
    parser.add_argument(
        "--command-channel",
        default=os.getenv("WORKER_COMMAND_CHANNEL", "worker:commands"),
    )
    parser.add_argument(
        "--status-channel",
        default=os.getenv("WORKER_STATUS_CHANNEL", "worker:status"),
    )
    parser.add_argument(
        "--mjpeg-host", default=os.getenv("MJPEG_HOST", "127.0.0.1")
    )
    parser.add_argument(
        "--mjpeg-public-host", default=os.getenv("MJPEG_PUBLIC_HOST")
    )
    parser.add_argument(
        "--port-start", type=int, default=int(os.getenv("MJPEG_PORT_START", "8765"))
    )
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
        raise SystemExit(
            "The redis package is required. Install cv_worker/requirements.txt first."
        ) from exc

    client = redis.Redis.from_url(args.redis_url, decode_responses=True)
    try:
        client.ping()
    except RedisError as exc:
        raise SystemExit(f"Cannot reach Redis at {args.redis_url}: {exc}") from exc

    agent = RedisWorkerAgent(
        redis_client=client,
        project_root=args.project_root,
        worker_script=args.worker_script,
        command_channel=args.command_channel,
        status_channel=args.status_channel,
        redis_url=args.redis_url,
        mjpeg_host=args.mjpeg_host,
        mjpeg_public_host=args.mjpeg_public_host,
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
