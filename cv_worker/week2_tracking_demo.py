"""Run from the project root: python -m cv_worker.week2_tracking_demo."""

import argparse
import json
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if _ROOT not in sys.path:
    sys.path.insert(0, str(_ROOT))

import cv2

from cvcore.detection.yolo import YOLODetector
from cvcore.tracking.bytetrack import ByteTracker
from cvcore.tracking.trajectory import TrajectoryHistory
from cvcore.video_reader import VideoFileReader


def draw_tracks(frame, tracks, trajectories):
    for track in tracks:
        x1, y1, x2, y2 = map(int, track.bbox)

        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)

        cv2.putText(
            frame,
            f"ID {track.track_id}",
            (x1, max(y1 - 8, 0)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

        points = trajectories.history(track.track_id)
        points = [(int(x), int(y)) for x, y in points]

        for index in range(1, len(points)):
            cv2.line(
                frame,
                points[index - 1],
                points[index],
                (255, 0, 255),
                3,
                cv2.LINE_AA,
            )

    return frame


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Track video and record calibration.")
    parser.add_argument(
        "--source", type=Path, default=root / "cv_worker" / "videos" / "sample.mp4"
    )
    parser.add_argument("--model", default=str(root / "cv_worker" / "yolov8n.pt"))
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--track-thresh", type=float, default=0.5)
    parser.add_argument("--low-thresh", type=float, default=0.1)
    parser.add_argument("--match-thresh", type=float, default=0.8)
    parser.add_argument("--max-time-lost", type=int, default=30)
    parser.add_argument("--classes", type=int, nargs="+", default=None)
    parser.add_argument("--camera-id", default="sample_camera")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--max-frames", type=int, default=150)
    parser.add_argument(
        "--output",
        type=Path,
        default=root / "cv_worker" / "outputs" / "week2" / "tracked_sample.avi",
    )
    parser.add_argument(
        "--calibration-out", type=Path, default=root / "docs" / "week2_calibration.json"
    )
    parser.add_argument("--ground-distance-m", type=float, default=10.0)
    parser.add_argument("--known-speed-kph", type=float, default=20.0)
    args = parser.parse_args()
    args.source = (
        (root / args.source).resolve() if not args.source.is_absolute() else args.source
    )
    args.output = (
        (root / args.output).resolve() if not args.output.is_absolute() else args.output
    )
    args.calibration_out = (
        (root / args.calibration_out).resolve()
        if not args.calibration_out.is_absolute()
        else args.calibration_out
    )
    if args.max_frames < 1:
        parser.error("--max-frames must be at least 1.")
    if not args.source.is_file():
        parser.error(f"Video not found: {args.source}")
    detector = YOLODetector(
        model=args.model,
        confidence=args.confidence,
        classes=args.classes,
        device=args.device,
    )
    tracker = ByteTracker(
        track_thresh=args.track_thresh,
        low_thresh=args.low_thresh,
        match_thresh=args.match_thresh,
        max_time_lost=args.max_time_lost,
    )
    trajectories = TrajectoryHistory(max_length=50)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    writer = None
    fps = 10.0
    processed_frames = 0
    unique_ids: set[int] = set()
    started = time.perf_counter()
    try:
        with VideoFileReader(args.source) as reader:
            for frame in reader:
                detections = detector.detect(frame, camera_id=args.camera_id)
                payload = [
                    {"bbox": d.bbox, "confidence": d.confidence, "class_id": d.class_id}
                    for d in detections
                ]
                result = tracker.update(payload, camera_id=args.camera_id)
                for track in result.tracks:
                    unique_ids.add(track.track_id)
                trajectories.add_tracks(result.tracks)
                frame = draw_tracks(frame, result.tracks, trajectories)
                if writer is None:
                    height, width = frame.shape[:2]
                    writer = cv2.VideoWriter(
                        str(args.output),
                        cv2.VideoWriter_fourcc(*"XVID"),
                        fps,
                        (width, height),
                    )
                    if not writer.isOpened():
                        raise RuntimeError(
                            f"Could not open video writer: {args.output}"
                        )
                writer.write(frame)
                processed_frames += 1
                if processed_frames >= args.max_frames:
                    break
    finally:
        if writer is not None:
            writer.release()
    elapsed = max(time.perf_counter() - started, 1e-6)
    ground_distance_m = float(args.ground_distance_m)
    known_speed_kph = float(args.known_speed_kph)
    expected_pass_seconds = 3600.0 * ground_distance_m / (1000.0 * known_speed_kph)
    expected_pass_frames = expected_pass_seconds * fps
    calibration = {
        "clip": args.output.relative_to(root).as_posix(),
        "source": str(args.source.resolve()),
        "model": Path(args.model).name,
        "camera_id": args.camera_id,
        "device": args.device,
        "confidence": args.confidence,
        "track_thresh": args.track_thresh,
        "low_thresh": args.low_thresh,
        "match_thresh": args.match_thresh,
        "max_time_lost": args.max_time_lost,
        "classes": args.classes,
        "fps_assumed": fps,
        "processed_frames": processed_frames,
        "unique_tracks": len(unique_ids),
        "processing_fps": round(processed_frames / elapsed, 2),
        "ground_distance_m": ground_distance_m,
        "known_speed_kph": known_speed_kph,
        "expected_pass_seconds": round(expected_pass_seconds, 3),
        "expected_pass_frames": round(expected_pass_frames, 1),
    }
    args.calibration_out.parent.mkdir(parents=True, exist_ok=True)
    args.calibration_out.write_text(
        json.dumps(calibration, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(calibration, indent=2))


if __name__ == "__main__":
    main()
