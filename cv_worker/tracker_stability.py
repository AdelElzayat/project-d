"""Run ByteTrack on all sample clips and report MOT identity stability metrics."""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import logging
import time
from pathlib import Path
from typing import Any

from cv_worker.tracking_metrics import (
    evaluate_tracking,
    find_mot_ground_truth,
    load_mot_file,
)
from cv_worker.worker_cli import parse_classes
from cvcore.detection.settings import DetectorSettings
from cvcore.tracking.settings import TrackerSettings

logger = logging.getLogger(__name__)

VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".mpeg", ".mpg", ".m4v"}


def _csv_values(value: str, cast: type) -> list[Any]:
    values = [cast(part.strip()) for part in value.split(",") if part.strip()]
    if not values:
        raise argparse.ArgumentTypeError("expected a comma-separated list of values")
    return values


def _parse_class_map(value: str) -> dict[int, int]:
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


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if hasattr(value, "tolist"):
        converted = value.tolist()
        return converted if isinstance(converted, list) else [converted]
    return [value]


def _field(obj: Any, names: tuple[str, ...], default: Any = None) -> Any:
    for name in names:
        if isinstance(obj, dict) and name in obj:
            return obj[name]
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def _track_box_xyxy(track: Any) -> tuple[float, float, float, float] | None:
    value = _field(track, ("bbox", "bbox_xyxy", "xyxy", "tlbr"))
    if value is None:
        if all(_field(track, (name,)) is not None for name in ("x1", "y1", "x2", "y2")):
            value = [_field(track, (name,)) for name in ("x1", "y1", "x2", "y2")]
        else:
            return None
    value = _as_list(value)
    if len(value) == 1 and isinstance(value[0], (list, tuple)):
        value = list(value[0])
    if len(value) < 4:
        return None
    try:
        x1, y1, x2, y2 = (float(number) for number in value[:4])
    except (TypeError, ValueError):
        return None
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2, y2


def _extract_tracks(frame_result: Any) -> list[Any]:
    tracks = _field(frame_result, ("tracks", "objects", "detections"), [])
    if tracks is None:
        return []
    return _as_list(tracks)


def _mot_row(frame_number: int, track: Any) -> dict[str, Any] | None:
    track_id = _field(track, ("track_id", "id", "object_id"))
    box = _track_box_xyxy(track)
    if track_id is None or box is None:
        return None
    x1, y1, x2, y2 = box
    score = _field(track, ("score", "confidence", "conf"), 1.0)
    class_id = _field(track, ("class_id", "cls", "class_idx"), -1)
    try:
        return {
            "frame": frame_number,
            "track_id": int(track_id),
            "bbox": box,
            "x": x1,
            "y": y1,
            "width": x2 - x1,
            "height": y2 - y1,
            "score": float(score),
            "class_id": int(class_id),
        }
    except (TypeError, ValueError):
        return None


def _write_mot_predictions(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        for row in rows:
            writer.writerow(
                [
                    row["frame"],
                    row["track_id"],
                    f'{row["x"]:.3f}',
                    f'{row["y"]:.3f}',
                    f'{row["width"]:.3f}',
                    f'{row["height"]:.3f}',
                    f'{row["score"]:.5f}',
                    row["class_id"],
                    -1,
                    -1,
                ]
            )


def _run_tracker_on_cached_detections(
    frames: list[list[dict[str, Any]]],
    clip_stem: str,
    fps: float,
    settings: dict[str, Any],
) -> list[dict[str, Any]]:
    from cvcore.tracking.bytetrack import ByteTracker

    tracker = ByteTracker(
        track_thresh=settings["track_thresh"],
        low_thresh=settings["low_thresh"],
        match_thresh=settings["match_thresh"],
        max_time_lost=settings["max_time_lost"],
        frame_rate=fps if fps > 0 else 30.0,
    )
    predictions: list[dict[str, Any]] = []
    for frame_number, detections in enumerate(frames, start=1):
        result = tracker.update(detections, camera_id=clip_stem)
        for track in _extract_tracks(result):
            row = _mot_row(frame_number, track)
            if row is not None:
                predictions.append(row)
    return predictions


def _cache_video_detections(
    video_path: Path,
    detector: Any,
) -> tuple[list[list[Any]], float, int, float]:
    import cv2

    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise RuntimeError(f"Could not open sample clip: {video_path}")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
    if fps <= 0:
        fps = 25.0

    cached: list[list[Any]] = []
    total_detections = 0
    started = time.perf_counter()
    frame_number = 0
    try:
        while True:
            success, frame = capture.read()
            if not success:
                break
            frame_number += 1
            detections = detector.detect(frame, camera_id=video_path.stem)
            cached.append(detections)
            total_detections += len(detections)
    finally:
        capture.release()

    elapsed = max(time.perf_counter() - started, 1e-9)
    return cached, fps, total_detections, frame_number / elapsed


def _load_clip_roles(manifest_path: str | Path | None) -> dict[str, str]:
    if not manifest_path:
        return {}
    path = Path(manifest_path)
    if not path.is_file():
        logger.warning("Clip manifest not found; clip roles will be unassigned: %s", path)
        return {}
    roles: dict[str, str] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            clip = (row.get("clip") or "").strip()
            role = (row.get("role") or "").strip()
            if clip and role:
                roles[clip] = role
    return roles


def _settings_grid(args: argparse.Namespace) -> list[dict[str, Any]]:
    if not args.sweep:
        return [
            {
                "track_thresh": args.track_thresh,
                "low_thresh": args.low_thresh,
                "match_thresh": args.match_thresh,
                "max_time_lost": args.max_time_lost,
            }
        ]
    combinations = itertools.product(
        _csv_values(args.track_thresh_values, float),
        _csv_values(args.match_thresh_values, float),
        _csv_values(args.max_time_lost_values, int),
    )
    return [
        {
            "track_thresh": track_thresh,
            "low_thresh": args.low_thresh,
            "match_thresh": match_thresh,
            "max_time_lost": max_time_lost,
        }
        for track_thresh, match_thresh, max_time_lost in combinations
    ]


def _settings_id(settings: dict[str, Any], index: int, total: int) -> str:
    if total == 1:
        return "baseline"
    return f"r{index:03d}_tt{settings['track_thresh']:.2f}_mt{settings['match_thresh']:.2f}_lost{settings['max_time_lost']}"


def run(args: argparse.Namespace) -> Path:
    from cvcore.detection.yolo import YOLODetector

    video_root = Path(args.videos).expanduser().resolve()
    annotation_root = Path(args.annotations).expanduser().resolve()
    output_root = Path(args.output).expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    if not video_root.is_dir():
        raise FileNotFoundError(f"Video directory not found: {video_root}")
    videos = sorted(path for path in video_root.rglob("*") if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS)
    if not videos:
        raise FileNotFoundError(f"No sample clips found in: {video_root}")

    settings_grid = _settings_grid(args)
    clip_roles = _load_clip_roles(args.manifest)
    detector = YOLODetector(
        model=args.model,
        confidence=args.confidence,
        classes=args.classes,
        device=args.device,
    )
    summary_path = output_root / "summary.csv"
    fields = [
        "clip",
        "clip_role",
        "run_id",
        "model",
        "confidence",
        "classes",
        "track_thresh",
        "low_thresh",
        "match_thresh",
        "max_time_lost",
        "frames",
        "source_fps",
        "inference_fps",
        "detector_detections",
        "predicted_detections",
        "unique_track_ids",
        "ground_truth_file",
        "ground_truth_detections",
        "matched_ground_truth_detections",
        "id_switches",
        "fragmentations",
        "idf1",
        "id_switches_per_trajectory",
        "fragmentations_per_trajectory",
        "unique_ids_per_gt_track",
        "recall_at_iou",
        "iou_threshold",
        "status",
    ]
    summary_rows: list[dict[str, Any]] = []

    for clip_index, video_path in enumerate(videos, start=1):
        logger.info("[%s/%s] Detecting objects in %s", clip_index, len(videos), video_path.name)
        try:
            cached_detections, fps, detection_count, inference_fps = _cache_video_detections(
                video_path, detector
            )
        except Exception as exc:
            logger.exception("Could not process %s", video_path)
            summary_rows.append(
                {
                    "clip": video_path.name,
                    "clip_role": clip_roles.get(video_path.name, "unassigned"),
                    "run_id": "",
                    "model": args.model,
                    "confidence": args.confidence,
                    "track_thresh": "",
                    "low_thresh": "",
                    "match_thresh": "",
                    "max_time_lost": "",
                    "frames": 0,
                    "source_fps": "",
                    "inference_fps": "",
                    "detector_detections": 0,
                    "predicted_detections": 0,
                    "unique_track_ids": 0,
                    "ground_truth_file": "",
                    "ground_truth_detections": "",
                    "matched_ground_truth_detections": "",
                    "id_switches": "",
                    "fragmentations": "",
                    "recall_at_iou": "",
                    "iou_threshold": args.iou_threshold,
                    "status": f"processing_error: {exc}",
                }
            )
            continue

        gt_path = find_mot_ground_truth(annotation_root, video_path.stem)
        gt_frames = (
            load_mot_file(gt_path, class_map=args.class_map) if gt_path else None
        )
        for run_index, settings in enumerate(settings_grid, start=1):
            run_id = _settings_id(settings, run_index, len(settings_grid))
            predictions = _run_tracker_on_cached_detections(cached_detections, video_path.stem, fps, settings)
            prediction_path = output_root / f"{video_path.stem}_{run_id}_tracks.txt"
            _write_mot_predictions(prediction_path, predictions)
            prediction_frames: dict[int, list[dict[str, Any]]] = {}
            for prediction in predictions:
                prediction_frames.setdefault(prediction["frame"], []).append(prediction)

            metrics: dict[str, Any] = {}
            status = "ok"
            if gt_frames is not None:
                metrics = evaluate_tracking(
                    gt_frames,
                    prediction_frames,
                    args.iou_threshold,
                    match_classes=True,
                )
            else:
                status = "missing_ground_truth_annotations"

            unique_track_ids = len({item["track_id"] for item in predictions})
            gt_trajectories = metrics.get("ground_truth_trajectories", "")
            row = {
                "clip": video_path.name,
                "clip_role": clip_roles.get(video_path.name, "unassigned"),
                "run_id": run_id,
                "model": args.model,
                "confidence": args.confidence,
                "classes": ",".join(str(item) for item in args.classes) if args.classes else "all",
                **settings,
                "frames": len(cached_detections),
                "source_fps": fps,
                "inference_fps": round(inference_fps, 3),
                "detector_detections": detection_count,
                "predicted_detections": len(predictions),
                "unique_track_ids": unique_track_ids,
                "ground_truth_file": str(gt_path) if gt_path else "",
                "ground_truth_detections": metrics.get("ground_truth_detections", ""),
                "matched_ground_truth_detections": metrics.get("matched_ground_truth_detections", ""),
                "id_switches": metrics.get("id_switches", ""),
                "fragmentations": metrics.get("fragmentations", ""),
                "idf1": metrics.get("idf1", ""),
                "id_switches_per_trajectory": metrics.get("id_switches_per_trajectory", ""),
                "fragmentations_per_trajectory": metrics.get("fragmentations_per_trajectory", ""),
                "unique_ids_per_gt_track": (
                    round(unique_track_ids / gt_trajectories, 3)
                    if gt_trajectories
                    else ""
                ),
                "recall_at_iou": metrics.get("recall_at_iou", ""),
                "iou_threshold": args.iou_threshold,
                "status": status,
            }
            summary_rows.append(row)
            logger.info(
                "%s | %s | IDs=%s | switches=%s | fragments=%s | status=%s",
                video_path.name,
                run_id,
                row["unique_track_ids"],
                row["id_switches"] if row["id_switches"] != "" else "N/A",
                row["fragmentations"] if row["fragmentations"] != "" else "N/A",
                status,
            )

    with summary_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(summary_rows)

    run_manifest = {
        "videos_directory": str(video_root),
        "annotations_directory": str(annotation_root),
        "model": args.model,
        "confidence": args.confidence,
        "classes": list(args.classes) if args.classes else None,
        "class_map": args.class_map,
        "device": args.device,
        "iou_threshold": args.iou_threshold,
        "sweep": args.sweep,
        "runs_per_clip": len(settings_grid),
        "settings": settings_grid,
        "clip_count": len(videos),
    }
    (output_root / "run_manifest.json").write_text(
        json.dumps(run_manifest, indent=2), encoding="utf-8"
    )
    logger.info("Finished: %s", summary_path)
    return summary_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run tracker-stability evaluation over sample clips.")
    parser.add_argument("--videos", required=True, help="Directory containing all sample clips")
    parser.add_argument("--annotations", required=True, help="Directory containing CVAT MOT gt.txt files")
    parser.add_argument("--output", default="cv_worker/outputs/week4_stability")
    parser.add_argument("--manifest", default="docs/week4_clip_manifest.csv", help="CSV with clip,role columns")
    parser.add_argument("--model", required=True, help="Use the same YOLO weights as the worker pipeline")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--confidence", type=float, default=DetectorSettings().confidence)
    parser.add_argument("--classes", type=parse_classes, default=DetectorSettings().classes)
    parser.add_argument("--class-map", type=_parse_class_map, default=_parse_class_map("1:0,2:2"))
    parser.add_argument("--track-thresh", type=float, default=TrackerSettings().track_thresh)
    parser.add_argument("--low-thresh", type=float, default=TrackerSettings().low_thresh)
    parser.add_argument("--match-thresh", type=float, default=TrackerSettings().match_thresh)
    parser.add_argument("--max-time-lost", type=int, default=TrackerSettings().max_time_lost)
    parser.add_argument("--iou-threshold", type=float, default=0.50)
    parser.add_argument("--sweep", action="store_true", help="Sweep the provided track/match/lost values")
    parser.add_argument("--track-thresh-values", default="0.40,0.50,0.60")
    parser.add_argument("--match-thresh-values", default="0.40,0.50,0.60")
    parser.add_argument("--max-time-lost-values", default="20,40,60")
    parser.add_argument("--verbose", action="store_true")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    try:
        output = run(args)
    except Exception as exc:
        logger.exception("Tracker stability run failed")
        raise SystemExit(1) from exc
    print(f"Summary written to: {output}")


if __name__ == "__main__":
    main()
