"""Run a camera pipeline, publish analytics, and serve annotated MJPEG."""

import logging
import math
import os
import time
import webbrowser
from argparse import BooleanOptionalAction, Namespace
from contextlib import closing
from pathlib import Path

import cv2
from redis.exceptions import RedisError

from contracts.analytics import AnalyticsResult
from contracts.tracking import FrameResult
from cv_worker.camera_config import CameraConfig, load_camera_config
from cv_worker.mjpeg_server import MJPEGServer
from cv_worker.redis_publisher import RedisPublisher
from cv_worker.week2_tracking_demo import draw_tracks
from cv_worker.worker_cli import PROJECT_ROOT, build_parser, resolve_source
from cvcore.analytics.engine import AnalyticsEngine
from cvcore.detection.yolo import YOLODetector
from cvcore.tracking.bytetrack import ByteTracker
from cvcore.tracking.trajectory import TrajectoryHistory

logger = logging.getLogger(__name__)
SOURCE_RETRY_SECONDS = 2
FPS_LOG_INTERVAL = 5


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


def playback_frames(source: str | int, *, camera_id: str, loop: bool, retry: bool):
    """Yield each frame, its source FPS, and whether it starts a new pass."""
    while True:
        capture = cv2.VideoCapture()
        read_frame = False

        try:
            if capture.open(source):
                fps = capture.get(cv2.CAP_PROP_FPS)
                if not math.isfinite(fps) or fps <= 0:
                    fps = 30.0

                while True:
                    success, frame = capture.read()
                    if not success:
                        break
                    new_pass = not read_frame
                    read_frame = True
                    yield frame, fps, new_pass
        except cv2.error:
            if not retry:
                raise
        finally:
            capture.release()

        if loop and read_frame:
            continue
        if not retry:
            return

        logger.warning(
            "Camera %s source unavailable. Retrying in %s s.",
            camera_id,
            SOURCE_RETRY_SECONDS,
        )
        time.sleep(SOURCE_RETRY_SECONDS)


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
    source_time = 0.0
    pass_start_time = 0.0
    last_track_id = 0
    id_offset = 0
    active_size = None
    user_stopped = False

    with closing(RedisPublisher(redis_url=args.redis_url)) as publisher:
        publisher.ping()
        logger.info("Redis connected on channel %s.", publisher.channel)

        detector = YOLODetector(
            model=args.model,
            confidence=args.confidence,
            classes=args.classes,
            device=resolve_device(args.device),
        )
        trajectories = TrajectoryHistory(max_length=50)
        analytics_engine = AnalyticsEngine()

        with MJPEGServer(host=args.host, port=args.port) as stream:
            logger.info("Camera %s loaded %d analytics rules.", args.camera_id, len(config.rules))
            logger.info("Browser viewer: %s/", stream.url)
            logger.info("MJPEG stream: %s/stream.mjpg", stream.url)

            if args.show:
                cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
            if args.open_browser:
                webbrowser.open(stream.url + "/")
                if not stream.wait_for_viewer(timeout=10):
                    logger.info("Starting playback. Open the viewer URL manually if needed.")

            started = last_log = time.monotonic()
            last_logged_frames = 0
            frames = playback_frames(source, camera_id=args.camera_id, loop=loop, retry=retry)

            with closing(frames):
                for frame, fps, new_pass in frames:
                    frame_started = time.monotonic()
                    height, width = frame.shape[:2]

                    if new_pass or active_size != (width, height):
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
                        id_offset = last_track_id
                        pass_start_time = source_time
                        zones = config.rules_in_pixels(width, height)
                        active_size = (width, height)

                    detections = detector.detect(frame, camera_id=args.camera_id)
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
                    source_time = pass_start_time + result.timestamp
                    result = result.model_copy(update={
                        "frame_id": processed_frames,
                        "timestamp": source_time,
                        "tracks": tracks,
                    })

                    analytics = analytics_engine.process(
                        tracks, zones=zones, timestamp=result.timestamp,
                    )
                    publisher.publish_frame(result, analytics)

                    for event in analytics.events:
                        logger.info(
                            "Camera %s | %s | track %s",
                            args.camera_id,
                            event.payload.event_type.value,
                            event.payload.track_id,
                        )

                    trajectories.add_tracks(tracks)
                    annotated = draw_tracks(frame.copy(), tracks, trajectories)
                    annotated = draw_analytics(annotated, result, analytics)
                    stream.publish(annotated, frame_id=result.frame_id)

                    now = time.monotonic()
                    if now - last_log >= FPS_LOG_INTERVAL:
                        logger.info(
                            "Camera %s | FPS %.2f | frames %d | current %s | unique %s",
                            args.camera_id,
                            (processed_frames - last_logged_frames) / (now - last_log),
                            processed_frames,
                            analytics.current_counts,
                            analytics.total_unique_counts,
                        )
                        last_log, last_logged_frames = now, processed_frames

                    remaining = max(0.0, 1.0 / fps - (now - frame_started))
                    if args.show:
                        cv2.imshow(window_name, annotated)
                        key = cv2.waitKey(max(1, round(remaining * 1000))) & 0xFF
                        if key == ord(" "):
                            key = cv2.waitKey(0) & 0xFF
                        if key == ord("q"):
                            user_stopped = True
                            break
                    elif remaining:
                        time.sleep(remaining)

                    if args.max_frames and processed_frames >= args.max_frames:
                        break

            if not processed_frames:
                raise RuntimeError("The video did not contain any readable frames.")

            stream.finish()
            logger.info(
                "Camera %s finished %d frames | average FPS %.2f",
                args.camera_id,
                processed_frames,
                processed_frames / (time.monotonic() - started),
            )

            if not args.exit_on_end and not user_stopped:
                logger.info("Last frame remains available. Press Ctrl+C to stop.")
                while True:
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
        "--backend-url",
        default=os.getenv("WORKER_BACKEND_URL"),
        help="Load camera settings and analytics rules from this backend.",
    )
    parser.add_argument(
        "--loop",
        action=BooleanOptionalAction,
        help="Loop a local video. On by default when using backend configuration.",
    )

    args = parser.parse_args()
    args.camera_id = args.camera_id.strip()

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
