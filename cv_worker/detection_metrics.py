from __future__ import annotations

from pathlib import Path
from typing import Any

from cv_worker.tracking_metrics import box_iou

Box = tuple[float, float, float, float]


def load_yolo_ground_truth(
    directory: str | Path,
    *,
    width: int,
    height: int,
    class_map: dict[int, int] | None = None,
) -> dict[int, list[dict[str, Any]]]:
    root = Path(directory)
    frames: dict[int, list[dict[str, Any]]] = {}
    for path in sorted(root.glob("*.txt")):
        try:
            frame = int(path.stem)
        except ValueError:
            continue
        boxes: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8-sig") as handle:
            for line in handle:
                parts = line.split()
                if len(parts) != 5:
                    continue
                class_id = int(float(parts[0]))
                center_x, center_y, box_width, box_height = (
                    float(value) for value in parts[1:]
                )
                if class_map is not None:
                    class_id = class_map.get(class_id, class_id)
                half_width = box_width / 2.0
                half_height = box_height / 2.0
                bbox: Box = (
                    (center_x - half_width) * width,
                    (center_y - half_height) * height,
                    (center_x + half_width) * width,
                    (center_y + half_height) * height,
                )
                boxes.append({"class_id": class_id, "bbox": bbox})
        frames[frame] = boxes
    return frames


def _average_precision(
    matched: list[bool],
    confidences: list[float],
    total_ground_truth: int,
) -> float:
    if total_ground_truth == 0:
        return 0.0

    order = sorted(range(len(matched)), key=lambda index: -confidences[index])
    true_positives = 0
    false_positives = 0
    recalls: list[float] = []
    precisions: list[float] = []
    for index in order:
        if matched[index]:
            true_positives += 1
        else:
            false_positives += 1
        recalls.append(true_positives / total_ground_truth)
        precisions.append(true_positives / (true_positives + false_positives))

    recall_curve = [0.0, *recalls, 1.0]
    precision_curve = [0.0, *precisions, 0.0]
    for index in range(len(precision_curve) - 2, -1, -1):
        precision_curve[index] = max(
            precision_curve[index], precision_curve[index + 1]
        )

    average = 0.0
    for index in range(len(recall_curve) - 1):
        if recall_curve[index + 1] != recall_curve[index]:
            average += (
                recall_curve[index + 1] - recall_curve[index]
            ) * precision_curve[index + 1]
    return average


def evaluate_detections(
    ground_truth: dict[int, list[dict[str, Any]]],
    predictions: dict[int, list[dict[str, Any]]],
    *,
    iou_threshold: float = 0.5,
    class_ids: tuple[int, ...] = (0, 2),
) -> dict[str, Any]:
    if not 0.0 <= iou_threshold <= 1.0:
        raise ValueError("iou_threshold must be between 0 and 1")

    selected_classes = set(class_ids)
    ground_truth_items: list[dict[str, Any]] = []
    ground_truth_counts = {int(class_id): 0 for class_id in selected_classes}
    for frame, boxes in sorted(ground_truth.items()):
        for box in boxes:
            class_id = int(box.get("class_id", 0))
            if class_id not in selected_classes:
                continue
            ground_truth_items.append(
                {
                    "frame": frame,
                    "class_id": class_id,
                    "bbox": tuple(box["bbox"]),
                    "matched": False,
                }
            )
            ground_truth_counts[class_id] += 1

    prediction_items: list[dict[str, Any]] = []
    for frame, boxes in sorted(predictions.items()):
        for box in boxes:
            class_id = int(box.get("class_id", 0))
            if class_id not in selected_classes:
                continue
            prediction_items.append(
                {
                    "frame": frame,
                    "class_id": class_id,
                    "bbox": tuple(box["bbox"]),
                    "confidence": float(box.get("confidence", 1.0)),
                    "matched": False,
                }
            )
    prediction_items.sort(key=lambda item: item["confidence"], reverse=True)

    for prediction in prediction_items:
        best_overlap = -1.0
        best_match: dict[str, Any] | None = None
        for item in ground_truth_items:
            if (
                item["matched"]
                or item["frame"] != prediction["frame"]
                or item["class_id"] != prediction["class_id"]
            ):
                continue
            overlap = box_iou(item["bbox"], prediction["bbox"])
            if overlap >= iou_threshold and overlap > best_overlap:
                best_overlap = overlap
                best_match = item
        if best_match is not None:
            best_match["matched"] = True
            prediction["matched"] = True

    true_positives = sum(1 for item in prediction_items if item["matched"])
    false_positives = len(prediction_items) - true_positives
    total_ground_truth = sum(ground_truth_counts.values())

    ap_by_class: dict[int, float] = {}
    for class_id in sorted(selected_classes):
        total = ground_truth_counts[class_id]
        if total == 0:
            continue
        class_predictions = [
            item for item in prediction_items if item["class_id"] == class_id
        ]
        ap_by_class[class_id] = _average_precision(
            [item["matched"] for item in class_predictions],
            [item["confidence"] for item in class_predictions],
            total,
        )

    return {
        "iou_threshold": iou_threshold,
        "ground_truth_boxes": total_ground_truth,
        "predicted_boxes": len(prediction_items),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "precision": (
            true_positives / len(prediction_items) if prediction_items else 0.0
        ),
        "recall": (
            true_positives / total_ground_truth if total_ground_truth else 0.0
        ),
        "ap_by_class": ap_by_class,
        "map_50": (
            sum(ap_by_class.values()) / len(ap_by_class) if ap_by_class else 0.0
        ),
    }
