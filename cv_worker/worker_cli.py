from __future__ import annotations

import argparse
import os
from argparse import BooleanOptionalAction
from pathlib import Path

from cv_worker.frame_processor import parse_crop, parse_resolution
from cvcore.detection.settings import MODEL_SIZE_FILES, DetectorSettings
from cvcore.tracking.settings import TrackerSettings

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_DETECTOR = DetectorSettings()
DEFAULT_TRACKER = TrackerSettings()


class _ExplicitOption(argparse.Action):
    """Store a value and record that it was supplied on the command line."""

    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)
        setattr(namespace, f"{self.dest}_explicit", True)


def parse_classes(value: str) -> list[int] | None:
    text = value.strip()

    if not text or text.lower() == "all":
        return None

    return [int(part) for part in text.split(",") if part.strip()]


def resolve_source(value: str | int) -> str | int:
    if isinstance(value, int):
        return value

    text = str(value).strip()

    if text.isdigit():
        return int(text)

    return text


def build_parser(
    description: str | None = None,
) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)

    parser.add_argument(
        "--source",
        type=str,
        default=str(PROJECT_ROOT / "cv_worker" / "videos" / "sample.mp4"),
    )
    parser.add_argument(
        "--model",
        type=Path,
        default=PROJECT_ROOT / MODEL_SIZE_FILES[DEFAULT_DETECTOR.model_size],
    )
    parser.add_argument(
        "--model-size",
        action=_ExplicitOption,
        choices=tuple(MODEL_SIZE_FILES),
        default=DEFAULT_DETECTOR.model_size,
        help="YOLO weight size; nano was the fastest size in the benchmark.",
    )
    parser.set_defaults(model_size_explicit=False, inference_size_explicit=False)
    parser.add_argument("--camera-id", default="camera_1")
    parser.add_argument(
        "--device",
        default="auto",
        help="'auto' picks CUDA when available, otherwise CPU.",
    )
    parser.add_argument(
        "--confidence",
        type=float,
        default=DEFAULT_DETECTOR.confidence,
    )
    parser.add_argument(
        "--classes",
        type=parse_classes,
        default=DEFAULT_DETECTOR.classes,
        help="Comma-separated COCO class IDs, or 'all'.",
    )
    parser.add_argument(
        "--frame-skip",
        type=int,
        default=DEFAULT_DETECTOR.frame_skip,
        help="Skip this many captured frames between processed frames.",
    )
    parser.add_argument(
        "--resolution",
        type=parse_resolution,
        default=DEFAULT_DETECTOR.resolution,
        metavar="WxH",
        help="Resize each frame to this resolution before detection.",
    )
    parser.add_argument(
        "--inference-size",
        action=_ExplicitOption,
        type=int,
        default=DEFAULT_DETECTOR.inference_size,
        metavar="PIXELS",
        help=(
            "YOLO inference image size. Defaults to 640; when --resolution is set "
            "without this option, the longest configured side is used."
        ),
    )
    parser.add_argument(
        "--track-thresh",
        type=float,
        default=DEFAULT_TRACKER.track_thresh,
    )
    parser.add_argument(
        "--low-thresh",
        type=float,
        default=DEFAULT_TRACKER.low_thresh,
    )
    parser.add_argument(
        "--match-thresh",
        type=float,
        default=DEFAULT_TRACKER.match_thresh,
    )
    parser.add_argument(
        "--max-time-lost",
        type=int,
        default=DEFAULT_TRACKER.max_time_lost,
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=120,
        help="0 processes the whole video.",
    )
    parser.add_argument(
        "--redis-url",
        default="redis://localhost:6379/0",
    )
    parser.add_argument(
        "--backend-url",
        default=os.getenv("WORKER_BACKEND_URL"),
        help="Load camera settings and analytics rules from this backend.",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--mjpeg-public-host",
        default=os.getenv("MJPEG_PUBLIC_HOST"),
        help="Host advertised in MJPEG URLs; the server still binds --host.",
    )
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument(
        "--frame-queue-size",
        type=int,
        default=2,
        help="Maximum buffered frames. The oldest frame drops when the queue fills.",
    )
    parser.add_argument(
        "--jpeg-quality",
        type=int,
        default=85,
        help="JPEG quality for the MJPEG stream (0-100).",
    )
    parser.add_argument(
        "--crop",
        type=parse_crop,
        default=None,
        metavar="X,Y,W,H",
        help="Detect only inside this original-frame region; analytics stay in full-frame coordinates.",
    )
    parser.add_argument(
        "--speed-calibration",
        type=Path,
        default=None,
        help="JSON homography calibration used to show estimated real-world speed.",
    )
    parser.add_argument(
        "--snapshots",
        action=BooleanOptionalAction,
        default=False,
        help="Save a JPEG snapshot for frames that produce analytics events.",
    )
    parser.add_argument(
        "--snapshot-dir",
        type=Path,
        default=PROJECT_ROOT / "cv_worker" / "outputs" / "snapshots",
        help="Directory where event snapshots are written.",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Also show the OpenCV preview window.",
    )
    parser.add_argument(
        "--open-browser",
        action="store_true",
        help="Open the browser viewer before playback.",
    )
    parser.add_argument(
        "--exit-on-end",
        action="store_true",
        help="Close the server when playback finishes.",
    )

    return parser


def available_flags(
    parser: argparse.ArgumentParser | None = None,
) -> set[str]:
    parser = parser or build_parser()
    return {
        option
        for action in parser._actions
        for option in action.option_strings
        if option.startswith("--")
    }
