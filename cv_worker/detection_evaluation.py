from __future__ import annotations

import argparse
import csv
import logging
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2

from cv_worker.detection_metrics import evaluate_detections, load_yolo_ground_truth
from cv_worker.worker_cli import PROJECT_ROOT, parse_classes
from cvcore.detection.settings import MODEL_SIZE_FILES
from cvcore.detection.yolo import YOLODetector

logger = logging.getLogger(__name__)

CSV_FIELDS = [
    "timestamp",
    "model",
    "device",
    "confidence",
    "clip",
    "clip_role",
    "annotated_frames",
    "ground_truth_boxes",
    "predicted_boxes",
    "true_positives",
    "false_positives",
    "precision",
    "recall",
    "ap_person",
    "ap_car",
    "map_50",
    "avg_fps",
    "latency_mean_ms",
    "latency_median_ms",
    "latency_p95_ms",
    "annotation_frames_missing",
    "iou_threshold",
]


def parse_class_map(value: str) -> dict[int, int]:
    mapping: dict[int, int] = {}
    for part in value.split(","):
        if not part.strip():
            continue
        source, _, target = part.partition(":")
        if not target.strip():
            raise argparse.ArgumentTypeError(
                "class map entries must use source:target"
            )
        mapping[int(source)] = int(target)
    return mapping


def video_dimensions(video_path: Path) -> tuple[int, int]:
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise FileNotFoundError(f"Could not open video: {video_path}")
    try:
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        capture.release()
    if width < 1 or height < 1:
        raise ValueError(f"Could not read video dimensions: {video_path}")
    return width, height


def read_annotated_frames(
    video_path: Path, frame_numbers: list[int]
) -> dict[int, Any]:
    wanted = set(frame_numbers)
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise FileNotFoundError(f"Could not open video: {video_path}")
    frames: dict[int, Any] = {}
    number = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            number += 1
            if number in wanted:
                frames[number] = frame
    finally:
        capture.release()
    missing = sorted(wanted - set(frames))
    if missing:
        logger.warning(
            "Skipping %d annotated frames without matching video frames: %s",
            len(missing),
            missing[:10],
        )
    return frames


def run(args: argparse.Namespace) -> list[dict[str, Any]]:
    video_path = Path(args.video).expanduser().resolve()
    annotation_root = Path(args.annotations).expanduser().resolve()
    yolo_directory = annotation_root / args.clip / "yolo"
    if not yolo_directory.is_dir():
        raise FileNotFoundError(f"YOLO annotation directory not found: {yolo_directory}")
    if not video_path.is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")
    if not 0.0 <= args.iou_threshold <= 1.0:
        raise ValueError("iou_threshold must be between 0 and 1")
    if args.warmup < 0:
        raise ValueError("warmup must be zero or greater")

    width, height = video_dimensions(video_path)
    ground_truth = load_yolo_ground_truth(
        yolo_directory,
        width=width,
        height=height,
        class_map=args.class_map,
    )
    annotated_frame_numbers = sorted(ground_truth)
    if not annotated_frame_numbers:
        raise ValueError(f"No annotated frames found in {yolo_directory}")
    frames = read_annotated_frames(video_path, annotated_frame_numbers)
    frame_numbers = sorted(frames)
    if not frame_numbers:
        raise ValueError(f"No annotated frames found in the video: {video_path}")
    ground_truth = {number: ground_truth[number] for number in frame_numbers}

    results: list[dict[str, Any]] = []
    for model_name in args.models:
        model_path = Path(model_name).expanduser()
        if not model_path.is_absolute():
            model_path = PROJECT_ROOT / model_path
        detector = YOLODetector(
            model=model_path,
            confidence=args.confidence,
            classes=args.classes,
            device=args.device,
        )

        for _ in range(args.warmup):
            detector.detect(frames[frame_numbers[0]], camera_id=args.clip)

        predictions: dict[int, list[dict[str, Any]]] = {}
        latencies: list[float] = []
        wall_start = time.perf_counter()
        for number in frame_numbers:
            started = time.perf_counter()
            detections = detector.detect(frames[number], camera_id=args.clip)
            latencies.append((time.perf_counter() - started) * 1000.0)
            predictions[number] = [
                {
                    "class_id": detection.class_id,
                    "confidence": detection.confidence,
                    "bbox": detection.bbox,
                }
                for detection in detections
            ]
        wall_seconds = time.perf_counter() - wall_start

        metrics = evaluate_detections(
            ground_truth,
            predictions,
            iou_threshold=args.iou_threshold,
            class_ids=tuple(args.classes or (0, 2)),
        )
        ordered_latencies = sorted(latencies)
        row = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "model": model_path.name,
            "device": args.device,
            "confidence": args.confidence,
            "clip": args.clip,
            "clip_role": args.clip_role,
            "annotated_frames": len(frame_numbers),
            "ground_truth_boxes": metrics["ground_truth_boxes"],
            "predicted_boxes": metrics["predicted_boxes"],
            "true_positives": metrics["true_positives"],
            "false_positives": metrics["false_positives"],
            "precision": round(metrics["precision"], 4),
            "recall": round(metrics["recall"], 4),
            "ap_person": round(metrics["ap_by_class"].get(0, 0.0), 4),
            "ap_car": round(metrics["ap_by_class"].get(2, 0.0), 4),
            "map_50": round(metrics["map_50"], 4),
            "avg_fps": round(len(frame_numbers) / wall_seconds, 2) if wall_seconds else 0.0,
            "latency_mean_ms": round(statistics.mean(latencies), 2),
            "latency_median_ms": round(statistics.median(latencies), 2),
            "latency_p95_ms": round(
                ordered_latencies[min(len(ordered_latencies) - 1, int(len(ordered_latencies) * 0.95))],
                2,
            ),
            "annotation_frames_missing": len(annotated_frame_numbers) - len(frame_numbers),
            "iou_threshold": args.iou_threshold,
        }
        results.append(row)
        logger.info(
            "%s | precision=%.4f recall=%.4f mAP@.5=%.4f | %.2f FPS | %.2f ms",
            row["model"],
            row["precision"],
            row["recall"],
            row["map_50"],
            row["avg_fps"],
            row["latency_mean_ms"],
        )

    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    file_exists = output.is_file()
    with output.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
        if not file_exists:
            writer.writeheader()
        writer.writerows(results)
    logger.info("Results appended to %s", output)
    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluate detection accuracy and speed on annotated frames")
    parser.add_argument(
        "--video",
        default=PROJECT_ROOT / "cv_worker" / "videos" / "sample2.mp4",
    )
    parser.add_argument(
        "--annotations",
        default=PROJECT_ROOT / "cv_worker" / "annotations",
    )
    parser.add_argument("--clip", default="video-sample")
    parser.add_argument("--clip-role", default="demo_tuning")
    parser.add_argument("--models", nargs="+", default=list(MODEL_SIZE_FILES.values()))
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--classes", type=parse_classes, default=[0, 2])
    parser.add_argument(
        "--class-map",
        type=parse_class_map,
        default={0: 0, 1: 2},
    )
    parser.add_argument("--iou-threshold", type=float, default=0.5)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument(
        "--output",
        default=PROJECT_ROOT / "docs" / "detection_evaluation.csv",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        run(args)
    except (FileNotFoundError, ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
