"""Week 3: run the CV pipeline, publish tracks, and serve annotated MJPEG."""

import math
import time
import webbrowser
from pathlib import Path

import cv2
from redis.exceptions import RedisError

from contracts.analytics import AnalyticsResult
from contracts.tracking import FrameResult
from cv_worker.mjpeg_server import MJPEGServer
from cv_worker.redis_publisher import RedisPublisher
from cv_worker.week2_tracking_demo import draw_tracks
from cv_worker.worker_cli import build_parser, resolve_source
from cvcore.analytics.engine import AnalyticsEngine
from cvcore.detection.yolo import YOLODetector
from cvcore.tracking.bytetrack import ByteTracker
from cvcore.tracking.trajectory import TrajectoryHistory
from cvcore.video_reader import VideoFileReader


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
    """Display Shataa's results from his existing analytics engine."""
    height, width = frame.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.55

    movements = {
        (movement.camera_id, movement.track_id): movement.direction.value
        for movement in analytics.movements
    }

    # Draw a movement label beside each tracked object.
    for track in result.tracks:
        label = movements[
            (track.camera_id, track.track_id)
        ].replace("_", " ")

        label_width = cv2.getTextSize(
            label, font, scale, 1
        )[0][0]

        x = max(
            0,
            min(int(track.bbox[0]), width - label_width - 4),
        )
        y = min(
            height - 5,
            max(20, int(track.bbox[3]) + 20),
        )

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
        (
            "Unique IDs this run: "
            + counts_text(analytics.total_unique_counts)
        ),
    ]

    # Wrap long summaries to fit the video width.
    lines = []

    for summary in summaries:
        line = ""

        for word in summary.split():
            candidate = f"{line} {word}".strip()
            text_width = cv2.getTextSize(
                candidate, font, scale, 1
            )[0][0]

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


def main() -> None:
    parser = build_parser(description=__doc__)

    args = parser.parse_args()

    source = resolve_source(args.source)
    live_source = isinstance(source, int) or "://" in str(source)

    if not live_source and not Path(str(source)).is_file():
        parser.error(f"Video not found: {source}")

    if not args.model.is_file():
        parser.error(f"Model not found: {args.model}")

    if args.max_frames < 0:
        parser.error("--max-frames must be 0 or greater.")

    if not 0.0 <= args.confidence <= 1.0:
        parser.error("--confidence must be between 0 and 1.")

    if not args.camera_id.strip():
        parser.error("--camera-id must not be empty.")

    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535.")

    # Read the source FPS for tracker timestamps and playback speed.
    capture = cv2.VideoCapture(
        source if isinstance(source, int) else str(source)
    )

    try:
        if not capture.isOpened():
            parser.error(f"Could not open video: {source}")

        fps = capture.get(cv2.CAP_PROP_FPS)
    finally:
        capture.release()

    if not math.isfinite(fps) or fps <= 0:
        if live_source:
            fps = 30.0
        else:
            parser.error("Could not read a valid FPS from this video.")

    publisher = RedisPublisher(redis_url=args.redis_url)
    window_name = "Week 3 worker"
    processed_frames = 0

    try:
        publisher.ping()
        print(f"Redis connected: {publisher.channel}")

        # Create each component once, before reading frames.
        detector = YOLODetector(
            model=args.model,
            confidence=args.confidence,
            classes=args.classes,
            device=resolve_device(args.device),
        )
        tracker = ByteTracker(
            track_thresh=args.track_thresh,
            low_thresh=args.low_thresh,
            match_thresh=args.match_thresh,
            max_time_lost=args.max_time_lost,
            frame_rate=fps,
        )
        trajectories = TrajectoryHistory(max_length=50)
        analytics_engine = AnalyticsEngine()

        with MJPEGServer(
            host=args.host,
            port=args.port,
        ) as stream:
            print(f"Browser viewer: {stream.url}/")
            print(f"MJPEG stream:   {stream.url}/stream.mjpg")
            print("Press Ctrl+C in this terminal to stop the worker.")

            if args.show:
                cv2.namedWindow(
                    window_name,
                    cv2.WINDOW_NORMAL,
                )

            if args.open_browser:
                webbrowser.open(stream.url + "/")

                print(
                    "Waiting up to 10 seconds "
                    "for the browser to connect..."
                )

                if not stream.wait_for_viewer(timeout=10.0):
                    print(
                        "Starting playback. "
                        "Open the viewer URL manually if needed."
                    )

            user_stopped = False

            with VideoFileReader(source) as reader:
                for frame_number, frame in enumerate(reader, start=1):
                    frame_started = time.monotonic()

                    # 1. Your YOLO wrapper detects objects.
                    detections = detector.detect(
                        frame,
                        camera_id=args.camera_id,
                    )

                    # 2. Baraa's tracker assigns IDs and returns FrameResult.
                    result: FrameResult = tracker.update(
                        detections,
                        camera_id=args.camera_id,
                    )
                    processed_frames = frame_number

                    # 3. Send the tracking result through your publisher.
                    # The publisher builds the backend's message:
                    # type, camera_id, UTC timestamp, and payload.
                    # Empty frames are also published.
                    subscriber_count = publisher.publish(result)

                    # 4. Reuse Shataa's analytics and Baraa's drawing helper.
                    analytics = analytics_engine.process(result.tracks)
                    trajectories.add_tracks(result.tracks)

                    annotated_frame = draw_tracks(
                        frame.copy(),
                        result.tracks,
                        trajectories,
                    )
                    annotated_frame = draw_analytics(
                        annotated_frame,
                        result,
                        analytics,
                    )

                    # 5. Send the annotated image to the browser stream.
                    stream.publish(
                        annotated_frame,
                        frame_id=result.frame_id,
                    )

                    track_ids = [
                        track.track_id
                        for track in result.tracks
                    ]

                    print(
                        f"Frame {result.frame_id}: "
                        f"{len(detections)} detections, "
                        f"{len(result.tracks)} tracks, "
                        f"IDs={track_ids}, "
                        f"Redis listeners={subscriber_count}, "
                        f"current={analytics.current_counts}, "
                        f"unique={analytics.total_unique_counts}"
                    )

                    # Allow for processing time when pacing playback.
                    elapsed = time.monotonic() - frame_started
                    remaining = max(0.0, 1.0 / fps - elapsed)

                    if args.show:
                        cv2.imshow(window_name, annotated_frame)

                        key = cv2.waitKey(
                            max(1, round(remaining * 1000))
                        ) & 0xFF

                        # Space pauses; another key resumes.
                        if key == ord(" "):
                            key = cv2.waitKey(0) & 0xFF

                        if key == ord("q"):
                            user_stopped = True
                            break

                    elif remaining:
                        time.sleep(remaining)

                    if (
                        args.max_frames
                        and frame_number >= args.max_frames
                    ):
                        break

            if not processed_frames:
                raise RuntimeError(
                    "The video did not contain any readable frames."
                )

            stream.finish()
            print(f"Finished processing {processed_frames} frames.")

            # Keep the final image available until the user stops.
            if not args.exit_on_end and not user_stopped:
                print(
                    "Video finished. Last frame remains available. "
                    "Press Ctrl+C to stop."
                )

                while True:
                    if args.show:
                        if cv2.waitKey(100) & 0xFF == ord("q"):
                            break
                    else:
                        time.sleep(0.2)

    except KeyboardInterrupt:
        print("\nStopped by user.")

    except RedisError as error:
        raise SystemExit(f"Redis error: {error}") from error

    except (OSError, RuntimeError, ValueError, cv2.error) as error:
        raise SystemExit(f"Worker error: {error}") from error

    finally:
        publisher.close()

        if args.show:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()