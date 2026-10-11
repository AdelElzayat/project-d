"""Run from the project root: python -m cv_worker.week2_detection_check."""

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if _ROOT not in sys.path:
    sys.path.insert(0, str(_ROOT))

from cvcore.detection.yolo import YOLODetector
from cvcore.video_reader import VideoFileReader


def main() -> None:
    root = Path(__file__).resolve().parent.parent

    parser = argparse.ArgumentParser(
        description="Check the Week 2 detector and reader."
    )

    parser.add_argument(
        "--source",
        type=Path,
        default=root / "videos" / "sample.mp4",
    )
    parser.add_argument(
        "--model",
        default=str(root / "yolov8n.pt"),
    )
    parser.add_argument(
        "--confidence",
        type=float,
        default=0.25,
    )
    parser.add_argument(
        "--classes",
        type=int,
        nargs="+",
        default=None,
    )
    parser.add_argument(
        "--device",
        default="0",
        help="0 for the first GPU, or cpu.",
    )
    parser.add_argument(
        "--camera-id",
        default="sample_camera",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=5,
    )

    args = parser.parse_args()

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

    processed_frames = 0
    detections_returned = 0
    first_detection = None

    with VideoFileReader(
        args.source,
        loop=args.loop,
    ) as reader:
        for frame in reader:
            detections = detector.detect(
                frame,
                camera_id=args.camera_id,
            )

            processed_frames += 1
            detections_returned += len(detections)

            if first_detection is None and detections:
                first_detection = detections[0].model_dump()

            if processed_frames >= args.max_frames:
                break

        video_restarts = reader.restarts

    report = {
        "model": args.model,
        "confidence": args.confidence,
        "classes": args.classes,
        "device": args.device,
        "camera_id": args.camera_id,
        "loop": args.loop,
        "processed_frames": processed_frames,
        "detections_returned": detections_returned,
        "video_restarts": video_restarts,
        "first_detection": first_detection,
    }

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()