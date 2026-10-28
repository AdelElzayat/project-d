"""Small, dependency-free ID-switch and fragmentation metrics for MOT exports."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

Box = tuple[float, float, float, float]


def xywh_to_xyxy(x: float, y: float, width: float, height: float) -> Box:
    return (x, y, x + width, y + height)


def box_iou(first: Box, second: Box) -> float:
    x1 = max(first[0], second[0])
    y1 = max(first[1], second[1])
    x2 = min(first[2], second[2])
    y2 = min(first[3], second[3])
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_first = max(0.0, first[2] - first[0]) * max(0.0, first[3] - first[1])
    area_second = max(0.0, second[2] - second[0]) * max(0.0, second[3] - second[1])
    union = area_first + area_second - intersection
    return intersection / union if union > 0.0 else 0.0


def load_mot_file(
    path: str | Path,
    class_map: dict[int, int] | None = None,
) -> dict[int, list[dict[str, Any]]]:
    """Read a CVAT MOT export `gt.txt` into frame-indexed GT boxes.

    CVAT MOT rows are frame, track_id, x, y, width, height, not_ignored,
    class_id, visibility, ... . A row whose not_ignored/confidence column is 0
    is skipped. If that column is absent, the row is retained.
    """
    frames: dict[int, list[dict[str, Any]]] = defaultdict(list)
    source = Path(path)
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        for line_number, row in enumerate(csv.reader(handle), start=1):
            if not row or row[0].strip().startswith("#"):
                continue
            if len(row) < 6:
                raise ValueError(f"Invalid MOT row in {source}:{line_number}; expected at least 6 columns")
            try:
                frame = int(float(row[0].strip()))
                track_id = int(float(row[1].strip()))
                x, y, width, height = (float(value.strip()) for value in row[2:6])
                not_ignored = float(row[6].strip()) if len(row) >= 7 and row[6].strip() else 1.0
            except ValueError as exc:
                raise ValueError(f"Invalid numeric MOT value in {source}:{line_number}") from exc
            if frame < 1 or width <= 0 or height <= 0 or not_ignored == 0:
                continue
            class_value = (
                int(float(row[7].strip()))
                if len(row) >= 8 and row[7].strip()
                else 0
            )
            if class_map is not None:
                class_value = class_map.get(class_value, class_value)
            frames[frame].append(
                {
                    "track_id": track_id,
                    "bbox": xywh_to_xyxy(x, y, width, height),
                    "class_id": class_value,
                }
            )
    return dict(frames)


def _greedy_iou_matches(
    ground_truth: list[dict[str, Any]],
    predictions: list[dict[str, Any]],
    iou_threshold: float,
    match_classes: bool = False,
) -> list[tuple[int, int]]:
    candidates: list[tuple[float, int, int]] = []
    for gt_index, gt in enumerate(ground_truth):
        for pred_index, prediction in enumerate(predictions):
            if match_classes and int(gt.get("class_id", 0)) != int(
                prediction.get("class_id", 0)
            ):
                continue
            overlap = box_iou(tuple(gt["bbox"]), tuple(prediction["bbox"]))
            if overlap >= iou_threshold:
                candidates.append((overlap, gt_index, pred_index))
    candidates.sort(reverse=True)
    used_gt: set[int] = set()
    used_predictions: set[int] = set()
    matches: list[tuple[int, int]] = []
    for _, gt_index, pred_index in candidates:
        if gt_index in used_gt or pred_index in used_predictions:
            continue
        used_gt.add(gt_index)
        used_predictions.add(pred_index)
        matches.append((gt_index, pred_index))
    return matches


def evaluate_tracking(
    ground_truth_frames: dict[int, list[dict[str, Any]]],
    prediction_frames: dict[int, list[dict[str, Any]]],
    iou_threshold: float = 0.5,
    match_classes: bool = False,
) -> dict[str, Any]:
    """Compute ID switches and trajectory fragmentations at a fixed IoU.

    `ground_truth_frames` and `prediction_frames` are maps from 1-based frame
    numbers to lists with `track_id` and `bbox` in xyxy coordinates. Matching is
    class-agnostic because CVAT class IDs may not match detector class IDs.
    Fragmentation counts an unmatched interval only when it is bounded by a
    matched state before and after; missed frames before a track's first match
    or after its final match are not counted as fragmentation.
    """
    if not 0.0 <= iou_threshold <= 1.0:
        raise ValueError("iou_threshold must be between 0 and 1")

    per_gt_observations: dict[int, list[tuple[int, int | None]]] = defaultdict(list)
    total_gt_detections = 0
    matched_gt_detections = 0
    frame_numbers = sorted(ground_truth_frames)

    for frame_number in frame_numbers:
        gt_items = ground_truth_frames.get(frame_number, [])
        pred_items = prediction_frames.get(frame_number, [])
        total_gt_detections += len(gt_items)
        matches = _greedy_iou_matches(
            gt_items, pred_items, iou_threshold, match_classes
        )
        match_by_gt = {
            gt_index: int(pred_items[pred_index]["track_id"])
            for gt_index, pred_index in matches
        }
        matched_gt_detections += len(matches)
        for gt_index, gt_item in enumerate(gt_items):
            gt_id = int(gt_item["track_id"])
            per_gt_observations[gt_id].append((frame_number, match_by_gt.get(gt_index)))

    id_switches = 0
    fragmentations = 0
    gt_trajectories = len(per_gt_observations)
    for observations in per_gt_observations.values():
        last_predicted_id: int | None = None
        has_previous_match = False
        tracked_before = False
        missed_after_match = False

        for _, predicted_id in observations:
            if predicted_id is None:
                if tracked_before:
                    missed_after_match = True
                continue

            if has_previous_match and predicted_id != last_predicted_id:
                id_switches += 1
            if tracked_before and missed_after_match:
                fragmentations += 1

            last_predicted_id = predicted_id
            has_previous_match = True
            tracked_before = True
            missed_after_match = False

    recall = matched_gt_detections / total_gt_detections if total_gt_detections else None

    per_gt_prediction_counts: dict[int, dict[int, int]] = defaultdict(
        lambda: defaultdict(int)
    )
    for gt_id, observations in per_gt_observations.items():
        for _, predicted_id in observations:
            if predicted_id is not None:
                per_gt_prediction_counts[gt_id][predicted_id] += 1

    candidates = sorted(
        (
            (count, gt_id, predicted_id)
            for gt_id, counts in per_gt_prediction_counts.items()
            for predicted_id, count in counts.items()
        ),
        reverse=True,
    )
    used_gt_ids: set[int] = set()
    used_prediction_ids: set[int] = set()
    idtp = 0
    for count, gt_id, predicted_id in candidates:
        if gt_id in used_gt_ids or predicted_id in used_prediction_ids:
            continue
        used_gt_ids.add(gt_id)
        used_prediction_ids.add(predicted_id)
        idtp += count

    total_prediction_detections = sum(
        len(items) for items in prediction_frames.values()
    )
    idfn = total_gt_detections - idtp
    idfp = total_prediction_detections - idtp
    idf1 = 2 * idtp / (2 * idtp + idfp + idfn) if idtp else 0.0
    trajectories = len(per_gt_observations)
    return {
        "id_switches": id_switches,
        "fragmentations": fragmentations,
        "ground_truth_trajectories": gt_trajectories,
        "ground_truth_detections": total_gt_detections,
        "matched_ground_truth_detections": matched_gt_detections,
        "recall_at_iou": recall,
        "iou_threshold": iou_threshold,
        "idtp": idtp,
        "idfp": idfp,
        "idfn": idfn,
        "idf1": idf1,
        "id_switches_per_trajectory": (
            id_switches / trajectories if trajectories else 0.0
        ),
        "fragmentations_per_trajectory": (
            fragmentations / trajectories if trajectories else 0.0
        ),
    }


def find_mot_ground_truth(annotation_root: str | Path, video_stem: str) -> Path | None:
    """Find common CVAT MOT export layouts for a given video stem."""
    root = Path(annotation_root)
    candidates = (
        root / f"{video_stem}.txt",
        root / f"{video_stem}.mot.txt",
        root / video_stem / "gt" / "gt.txt",
        root / video_stem / "gt.txt",
        root / "gt" / f"{video_stem}.txt",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None
