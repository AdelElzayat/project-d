"""Run a camera pipeline, publish analytics, and serve annotated MJPEG."""

import logging
import os
import time
import webbrowser
from argparse import BooleanOptionalAction, Namespace
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import cv2
from redis.exceptions import RedisError

from contracts.analytics import AnalyticsResult
from contracts.tracking import FrameResult
from cv_worker.aggregates import MinuteAggregator
from cv_worker.backend_client import BackendClient
from cv_worker.camera_config import CameraConfig, load_camera_config
from cv_worker.frame_capture import FrameCapture
from cv_worker.frame_processor import (
    crop_frame,
    resize_frame,
    scale_detections,
    translate_detections,
)
from cv_worker.mjpeg_server import MJPEGServer
from cv_worker.redis_publisher import RedisPublisher
from cv_worker.snapshot_capture import SnapshotCapture
from cv_worker.speed_calibration import SpeedEstimator, load_calibration
from cv_worker.week2_tracking_demo import draw_tracks
from cv_worker.worker_cli import PROJECT_ROOT, build_parser, resolve_source
from cvcore.analytics.engine import AnalyticsEngine
from cvcore.detection.settings import DEFAULT_INFERENCE_SIZE, MODEL_SIZE_FILES
from cvcore.detection.yolo import YOLODetector
from cvcore.rules import RuleEngine
from cvcore.tracking.bytetrack import ByteTracker
from cvcore.tracking.trajectory import TrajectoryHistory

logger = logging.getLogger(__name__)
FPS_LOG_INTERVAL = 5
HEARTBEAT_INTERVAL_SECONDS = 2.0


def mjpeg_stream_url(args: Namespace, stream: Any) -> str:
    """Return the stream URL advertised in heartbeats.

    The server keeps binding ``--host``; only the published host changes.
    """
    public_host = getattr(args, "mjpeg_public_host", None)
    if not public_host:
        return f"{stream.url}/stream.mjpg"
    port = urlsplit(stream.url).port or args.port
    return f"http://{str(public_host).strip()}:{port}/stream.mjpg"


def resolve_device(value: str) -> str:
    if value != "auto":
        return value

    try:
        import torch
    except ImportError:
        return "cpu"

    return "0" if torch.cuda.is_available() else "cpu"


def draw_analytics(
    frame,
    result: FrameResult,
    analytics: AnalyticsResult,
):
    """Display movement and counts on the preview."""
    height, width = frame.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.55

    movements = {
        (movement.camera_id, movement.track_id): movement.direction.value
        for movement in analytics.movements
    }

    for track in result.tracks:
        label = movements[
            (track.camera_id, track.track_id)
        ].replace("_", " ")

        label_width = cv2.getTextSize(label, font, scale, 1)[0][0]
        x = max(0, min(int(track.bbox[0]), width - label_width - 4))
        y = min(height - 5, max(20, int(track.bbox[3]) + 20))

        cv2.putText(
            frame, label, (x, y), font, scale,
            (0, 0, 0), 3, cv2.LINE_AA,
        )
        cv2.putText(
            frame, label, (x, y), font, scale,
            (0, 255, 255), 1, cv2.LINE_AA,
        )

    def counts_text(counts: dict[int, int]) -> str:
        entries = (
            f"class {key}: {value}"
            for key, value in counts.items()
        )
        return ", ".join(entries) or "none"

    summaries = [
        (
            f"{result.camera_id} | Frame {result.frame_id} "
            f"| Video {result.timestamp:.2f}s"
        ),
        "Current counts: " + counts_text(analytics.current_counts),
        "Unique IDs this pass: " + counts_text(analytics.total_unique_counts),
    ]

    lines = []
    for summary in summaries:
        line = ""

        for word in summary.split():
            candidate = f"{line} {word}".strip()
            text_width = cv2.getTextSize(candidate, font, scale, 1)[0][0]

            if line and text_width > width - 24:
                lines.append(line)
                line = word
            else:
                line = candidate

        lines.append(line)

    panel_bottom = min(height - 1, len(lines) * 25 + 12)
    cv2.rectangle(
        frame,
        (0, 0),
        (width - 1, panel_bottom),
        (25, 25, 25),
        -1,
    )

    for index, line in enumerate(lines):
        cv2.putText(
            frame,
            line,
            (10, 25 + index * 25),
            font,
            scale,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    return frame


def draw_speeds(frame, tracks, estimates):
    if not estimates:
        return frame

    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.5
    height, width = frame.shape[:2]
    by_track = {estimate.track_id: estimate for estimate in estimates}

    for track in tracks:
        estimate = by_track.get(track.track_id)
        if estimate is None:
            continue
        x = max(0, min(int(track.bbox[0]), width - 230))
        y = min(height - 5, max(20, int(track.bbox[3]) + 42))
        for index, label in enumerate((estimate.pixel_label, estimate.real_label)):
            position = (x, y + index * 20)
            cv2.putText(frame, label, position, font, scale, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(
                frame, label, position, font, scale, (255, 255, 0), 1, cv2.LINE_AA
            )

    return frame


def detect_and_report(detector, frame, camera_id: str, *, was_ok, report_status):
    try:
        detections = detector.detect(frame, camera_id=camera_id)
    except (cv2.error, OSError, RuntimeError, TypeError, ValueError) as error:
        if was_ok is not False:
            report_status(
                "detection_failure",
                phase="inference",
                error=type(error).__name__,
            )
        return None, False
    return detections, True


def run_worker(
    args: Namespace,
    source: str | int,
    config: CameraConfig,
    *,
    loop: bool,
    retry: bool,
) -> None:
    window_name = "CV worker"
    processed_frames = 0
    last_frame_at = None
    queue_delay_ms = None
    frame_latency_ms = None
    detection_ok = None
    last_track_id = 0
    id_offset = 0
    active_size = None
    active_pass = None
    user_stopped = False
    crop = getattr(args, "crop", None)
    frame_skip = getattr(args, "frame_skip", 0)
    resolution = getattr(args, "resolution", None)
    snapshot_capture = (
        SnapshotCapture(
            getattr(
                args,
                "snapshot_dir",
                PROJECT_ROOT / "cv_worker" / "outputs" / "snapshots",
            )
        )
        if getattr(args, "snapshots", False)
        else None
    )
    aggregator = MinuteAggregator(args.camera_id)
    calibration_path = getattr(args, "speed_calibration", None)
    speed_estimator = (
        SpeedEstimator(load_calibration(calibration_path))
        if calibration_path is not None
        else None
    )
    backend_url = getattr(args, "backend_url", None) or config.backend_url
    backend_client = (
        BackendClient(backend_url, config.token)
        if backend_url and config.token
        else None
    )

    with closing(RedisPublisher(redis_url=args.redis_url)) as publisher:
        publisher.ping()
        logger.info("Redis connected on channel %s.", publisher.channel)

        def report_status(event_type: str, **details: object) -> None:
            logger.info("Camera %s | %s | %s", args.camera_id, event_type, details)
            try:
                publisher.publish_status(args.camera_id, event_type, **details)
            except RedisError:
                logger.warning(
                    "Could not publish %s for camera %s.", event_type, args.camera_id
                )

        def publish_aggregates(payloads: list[dict[str, object]], *, reason: str) -> None:
            if backend_client is None:
                return
            for payload in payloads:
                try:
                    backend_client.post_aggregate(payload)
                except RuntimeError as error:
                    logger.warning(
                        "Could not post %s aggregate for camera %s: %s",
                        reason,
                        args.camera_id,
                        error,
                    )

        try:
            detector = YOLODetector(
                model=args.model,
                confidence=args.confidence,
                classes=args.classes,
                device=resolve_device(args.device),
                imgsz=getattr(args, "inference_size", DEFAULT_INFERENCE_SIZE),
            )
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            report_status(
                "detection_failure",
                phase="initialization",
                error=type(error).__name__,
            )
            raise
        trajectories = TrajectoryHistory(max_length=50)
        analytics_engine = AnalyticsEngine()
        rule_engine = RuleEngine()

        stream_options: dict[str, object] = {"host": args.host, "port": args.port}
        if hasattr(args, "jpeg_quality"):
            stream_options["jpeg_quality"] = args.jpeg_quality

        with MJPEGServer(**stream_options) as stream:
            logger.info("Camera %s loaded %d analytics rules.", args.camera_id, len(config.rules))
            mjpeg_url = mjpeg_stream_url(args, stream)
            logger.info("Browser viewer: %s/", stream.url)
            logger.info("MJPEG stream: %s", mjpeg_url)

            if args.show:
                cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
            if args.open_browser:
                webbrowser.open(stream.url + "/")
                if not stream.wait_for_viewer(timeout=10):
                    logger.info("Starting playback. Open the viewer URL manually if needed.")

            started = last_log = last_heartbeat = time.monotonic()
            last_logged_frames = heartbeat_frames = 0
            queue_size = args.frame_queue_size
            capture_options: dict[str, object] = {}
            if frame_skip:
                capture_options["frame_skip"] = frame_skip
            capture = FrameCapture(
                source,
                loop=loop,
                retry=retry,
                queue_size=queue_size,
                report_status=report_status,
                **capture_options,
            )

            def heartbeat(*, force: bool = False, finished: bool = False) -> None:
                nonlocal last_heartbeat, heartbeat_frames
                now = time.monotonic()
                elapsed = now - last_heartbeat
                if not force and elapsed < HEARTBEAT_INTERVAL_SECONDS:
                    return
                fps = (processed_frames - heartbeat_frames) / max(elapsed, 1e-6)
                try:
                    publisher.publish_heartbeat(
                        args.camera_id,
                        pid=os.getpid(),
                        fps=round(fps, 2) if not finished else 0.0,
                        last_frame_at=last_frame_at,
                        processed_frames=processed_frames,
                        dropped_frames=capture.dropped_frames,
                        queue_size=queue_size,
                        queue_delay_ms=queue_delay_ms,
                        frame_latency_ms=frame_latency_ms,
                        source_connected=capture.connected,
                        detection_ok=detection_ok,
                        mjpeg_url=mjpeg_url,
                        finished=finished,
                    )
                except RedisError:
                    logger.warning("Could not publish heartbeat for camera %s.", args.camera_id)
                last_heartbeat, heartbeat_frames = now, processed_frames

            heartbeat(force=True)
            with capture:
                while True:
                    heartbeat()
                    try:
                        captured = capture.read(timeout=0.2)
                    except StopIteration:
                        break
                    if captured is None:
                        if args.show and cv2.waitKey(1) & 0xFF == ord("q"):
                            user_stopped = True
                            break
                        continue

                    frame, fps = captured.image, captured.fps
                    queue_delay_ms = round((time.monotonic() - captured.captured_at) * 1000, 2)
                    height, width = frame.shape[:2]

                    if active_pass != captured.pass_id or active_size != (width, height):
                        # Reset motion history at a rewind or reconnect.
                        tracker = ByteTracker(
                            track_thresh=args.track_thresh,
                            low_thresh=args.low_thresh,
                            match_thresh=args.match_thresh,
                            max_time_lost=args.max_time_lost,
                            frame_rate=fps,
                        )
                        trajectories.reset()
                        analytics_engine.reset()
                        rule_engine.reset()
                        if speed_estimator is not None:
                            speed_estimator.reset()
                        id_offset = last_track_id
                        zones = config.rules_in_pixels(width, height)
                        active_size = (width, height)
                        active_pass = captured.pass_id

                    try:
                        detection_frame = crop_frame(frame, crop) if crop else frame
                    except ValueError as error:
                        if detection_ok is not False:
                            report_status("crop_failure", error=str(error))
                        detection_ok = False
                        continue

                    pre_resize_size = (
                        detection_frame.shape[1],
                        detection_frame.shape[0],
                    )
                    if resolution is not None:
                        detection_frame = resize_frame(detection_frame, resolution)

                    detections, detection_ok = detect_and_report(
                        detector,
                        detection_frame,
                        args.camera_id,
                        was_ok=detection_ok,
                        report_status=report_status,
                    )
                    if detections is None:
                        continue
                    if resolution is not None:
                        detections = scale_detections(
                            detections, resolution, pre_resize_size
                        )
                    if crop is not None:
                        detections = translate_detections(detections, crop)

                    result = tracker.update(detections, camera_id=args.camera_id)
                    tracks = result.tracks

                    if id_offset:
                        tracks = [
                            track.model_copy(update={"track_id": id_offset + track.track_id})
                            for track in tracks
                        ]
                    if tracks:
                        last_track_id = max(last_track_id, max(track.track_id for track in tracks))

                    processed_frames += 1
                    result = result.model_copy(update={
                        "frame_id": processed_frames,
                        "timestamp": captured.timestamp,
                        "tracks": tracks,
                    })

                    analytics = analytics_engine.process(
                        tracks, zones=zones, timestamp=result.timestamp,
                    )
                    speed_estimates = (
                        speed_estimator.update(
                            tracks, timestamp=result.timestamp, frame=result.frame_id
                        )
                        if speed_estimator is not None
                        else []
                    )
                    track_speeds = {
                        (estimate.camera_id, estimate.track_id): estimate.real_speed_kph
                        for estimate in speed_estimates
                    }
                    alerts = rule_engine.evaluate(
                        tracks,
                        zones,
                        timestamp=result.timestamp,
                        track_speeds=track_speeds,
                    )
                    if snapshot_capture is not None and analytics.events:
                        snapshot_path = snapshot_capture.save(
                            frame,
                            args.camera_id,
                            result.frame_id,
                            analytics.events[0].payload.event_id,
                        )
                        if snapshot_path is not None:
                            for event in analytics.events:
                                event.payload.metadata["snapshot_path"] = snapshot_path
                            logger.info(
                                "Camera %s saved snapshot %s.",
                                args.camera_id,
                                snapshot_path,
                            )
                        else:
                            logger.warning(
                                "Could not save a snapshot for camera %s frame %d.",
                                args.camera_id,
                                result.frame_id,
                            )
                    publisher.publish_frame(result, analytics, alerts=alerts)

                    for event in analytics.events:
                        logger.info(
                            "Camera %s | %s | track %s",
                            args.camera_id,
                            event.payload.event_type.value,
                            event.payload.track_id,
                        )

                    for alert in alerts:
                        logger.info(
                            "Camera %s | alert | %s | zone %s",
                            args.camera_id,
                            alert.payload.event_type.value,
                            alert.payload.zone_id,
                        )

                    publish_aggregates(
                        aggregator.update(analytics, event_count=len(analytics.events)),
                        reason="minute",
                    )

                    trajectories.add_tracks(tracks)
                    annotated = draw_tracks(frame.copy(), tracks, trajectories)
                    annotated = draw_analytics(annotated, result, analytics)
                    if speed_estimates:
                        annotated = draw_speeds(annotated, tracks, speed_estimates)
                    stream.publish(annotated, frame_id=result.frame_id)
                    last_frame_at = datetime.now(timezone.utc).isoformat()
                    frame_latency_ms = round(
                        (time.monotonic() - captured.captured_at) * 1000, 2
                    )

                    now = time.monotonic()
                    if now - last_log >= FPS_LOG_INTERVAL:
                        logger.info(
                            "Camera %s | FPS %.2f | frames %d | dropped %d "
                            "| queue %.1f ms | current %s | unique %s",
                            args.camera_id,
                            (processed_frames - last_logged_frames) / (now - last_log),
                            processed_frames,
                            capture.dropped_frames,
                            queue_delay_ms,
                            analytics.current_counts,
                            analytics.total_unique_counts,
                        )
                        last_log, last_logged_frames = now, processed_frames

                    if args.show:
                        cv2.imshow(window_name, annotated)
                        key = cv2.waitKey(1) & 0xFF
                        if key == ord(" "):
                            key = cv2.waitKey(0) & 0xFF
                        if key == ord("q"):
                            user_stopped = True
                            break

                    if args.max_frames and processed_frames >= args.max_frames:
                        break

            if not processed_frames:
                raise RuntimeError("The video did not contain any readable frames.")

            stream.finish()
            publish_aggregates(aggregator.flush(), reason="final")
            heartbeat(force=True, finished=True)
            logger.info(
                "Camera %s finished %d frames | average FPS %.2f",
                args.camera_id,
                processed_frames,
                processed_frames / (time.monotonic() - started),
            )

            if not args.exit_on_end and not user_stopped:
                logger.info("Last frame remains available. Press Ctrl+C to stop.")
                while True:
                    heartbeat(finished=True)
                    if args.show:
                        if cv2.waitKey(100) & 0xFF == ord("q"):
                            break
                    else:
                        time.sleep(0.2)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = build_parser(description=__doc__)
    default_source = parser.get_default("source")
    default_max_frames = parser.get_default("max_frames")

    parser.set_defaults(
        source=None,
        max_frames=None,
        redis_url=os.getenv("REDIS_URL") or parser.get_default("redis_url"),
    )
    parser.add_argument(
        "--loop",
        action=BooleanOptionalAction,
        help="Loop a local video. On by default when using backend configuration.",
    )

    args = parser.parse_args()
    args.camera_id = args.camera_id.strip()

    # An explicit --model-size always selects its bundled weights. Otherwise
    # --model is authoritative (including the parser's bundled default).
    if getattr(args, "model_size_explicit", False):
        args.model = PROJECT_ROOT / MODEL_SIZE_FILES[args.model_size]

    # Inference does not need to upscale small --resolution frames back to 640.
    if not getattr(args, "inference_size_explicit", False) and args.resolution:
        args.inference_size = max(args.resolution)

    if args.max_frames is None:
        args.max_frames = 0 if args.backend_url or args.loop else default_max_frames
    if args.loop is None:
        args.loop = bool(args.backend_url)

    if not args.model.is_file():
        parser.error(f"Model not found: {args.model}")
    if args.max_frames < 0:
        parser.error("--max-frames must be 0 or greater.")
    if not 0.0 <= args.confidence <= 1.0:
        parser.error("--confidence must be between 0 and 1.")
    if not args.camera_id:
        parser.error("--camera-id must not be empty.")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535.")
    if args.frame_queue_size < 1:
        parser.error("--frame-queue-size must be at least 1.")
    if args.frame_skip < 0:
        parser.error("--frame-skip must be 0 or greater.")
    if args.inference_size < 1:
        parser.error("--inference-size must be at least 1.")
    if not 0 <= args.jpeg_quality <= 100:
        parser.error("--jpeg-quality must be between 0 and 100.")

    config = CameraConfig()

    try:
        if args.backend_url:
            username = os.getenv("WORKER_BACKEND_USERNAME")
            password = os.getenv("WORKER_BACKEND_PASSWORD")
            if not username or not password:
                parser.error("Set WORKER_BACKEND_USERNAME and WORKER_BACKEND_PASSWORD.")
            config = load_camera_config(args.backend_url, args.camera_id, username, password)

        source_value = args.source or config.source
        if not source_value:
            if args.backend_url:
                parser.error("Set the camera's stream URL or supply --source.")
            source_value = default_source

        source = resolve_source(source_value)
        live = isinstance(source, int) or "://" in source
        loop = args.loop and not live
        retry = live or loop

        if not live:
            path = Path(source).expanduser()
            if args.source is None and args.backend_url and not path.is_absolute():
                path = PROJECT_ROOT / path
            source = str(path)
            if not retry and not path.is_file():
                parser.error(f"Video not found: {path}")

        run_worker(args, source, config, loop=loop, retry=retry)
    except KeyboardInterrupt:
        logger.info("Stopped by user.")
    except RedisError as error:
        raise SystemExit(f"Redis error: {error}") from error
    except (OSError, RuntimeError, TypeError, ValueError, cv2.error) as error:
        raise SystemExit(f"Worker error: {error}") from error
    finally:
        if args.show:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
