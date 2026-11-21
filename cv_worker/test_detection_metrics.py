import pytest

from cv_worker.detection_metrics import evaluate_detections, load_yolo_ground_truth


def box(x=0, y=0, size=10):
    return (x, y, x + size, y + size)


def prediction(confidence, class_id=0, bbox=None):
    return {
        "class_id": class_id,
        "confidence": confidence,
        "bbox": bbox if bbox is not None else box(),
    }


def test_perfect_detections_give_full_scores():
    ground_truth = {1: [{"class_id": 0, "bbox": box()}]}
    predictions = {1: [prediction(0.9)]}
    metrics = evaluate_detections(ground_truth, predictions)
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["map_50"] == 1.0
    assert metrics["ap_by_class"][0] == 1.0


def test_false_positive_reduces_precision():
    ground_truth = {1: [{"class_id": 0, "bbox": box()}]}
    predictions = {
        1: [prediction(0.9), prediction(0.8, bbox=box(100, 100))],
    }
    metrics = evaluate_detections(ground_truth, predictions)
    assert metrics["true_positives"] == 1
    assert metrics["false_positives"] == 1
    assert metrics["precision"] == 0.5


def test_missed_ground_truth_reduces_recall():
    ground_truth = {
        1: [{"class_id": 0, "bbox": box()}],
        2: [{"class_id": 0, "bbox": box()}],
    }
    predictions = {1: [prediction(0.9)]}
    metrics = evaluate_detections(ground_truth, predictions)
    assert metrics["recall"] == 0.5
    assert metrics["map_50"] == 0.5


def test_classes_are_not_matched_across_class_ids():
    ground_truth = {1: [{"class_id": 0, "bbox": box()}]}
    predictions = {1: [prediction(0.9, class_id=2)]}
    metrics = evaluate_detections(ground_truth, predictions)
    assert metrics["true_positives"] == 0
    assert metrics["recall"] == 0.0


def test_average_precision_rewards_correct_confidence_ordering():
    ground_truth = {
        1: [{"class_id": 0, "bbox": box()}],
        2: [{"class_id": 0, "bbox": box()}],
    }
    predictions = {
        1: [prediction(0.9)],
        2: [prediction(0.8)],
    }
    metrics = evaluate_detections(ground_truth, predictions)
    assert metrics["ap_by_class"][0] == 1.0


def test_load_yolo_ground_truth_converts_normalized_boxes(tmp_path):
    annotation = tmp_path / "000028.txt"
    annotation.write_text("0 0.5 0.5 0.2 0.4\n2 0.25 0.25 0.1 0.2\n", encoding="utf-8")
    frames = load_yolo_ground_truth(tmp_path, width=768, height=432)
    assert list(frames) == [28]
    assert frames[28][0]["class_id"] == 0
    assert frames[28][0]["bbox"] == pytest.approx((307.2, 129.6, 460.8, 302.4))
    assert frames[28][1]["class_id"] == 2


def test_load_yolo_ground_truth_applies_class_map(tmp_path):
    annotation = tmp_path / "000001.txt"
    annotation.write_text("1 0.5 0.5 0.2 0.2\n", encoding="utf-8")
    frames = load_yolo_ground_truth(tmp_path, width=100, height=100, class_map={1: 2})
    assert frames[1][0]["class_id"] == 2
