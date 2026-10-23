from cv_worker.tracking_metrics import evaluate_tracking, load_mot_file


def box(x=0):
    return (x, 0, x + 10, 10)


def test_perfect_tracking_has_no_switches_or_fragmentation():
    ground_truth = {
        1: [{"track_id": 7, "bbox": box()}],
        2: [{"track_id": 7, "bbox": box()}],
        3: [{"track_id": 7, "bbox": box()}],
    }
    predictions = {
        1: [{"track_id": 1, "bbox": box()}],
        2: [{"track_id": 1, "bbox": box()}],
        3: [{"track_id": 1, "bbox": box()}],
    }
    metrics = evaluate_tracking(ground_truth, predictions)
    assert metrics["id_switches"] == 0
    assert metrics["fragmentations"] == 0
    assert metrics["recall_at_iou"] == 1.0


def test_id_switch_is_counted_when_predicted_id_changes():
    ground_truth = {
        1: [{"track_id": 7, "bbox": box()}],
        2: [{"track_id": 7, "bbox": box()}],
    }
    predictions = {
        1: [{"track_id": 1, "bbox": box()}],
        2: [{"track_id": 2, "bbox": box()}],
    }
    assert evaluate_tracking(ground_truth, predictions)["id_switches"] == 1


def test_fragmentation_counts_only_internal_track_gaps():
    ground_truth = {
        1: [{"track_id": 7, "bbox": box()}],
        2: [{"track_id": 7, "bbox": box()}],
        3: [{"track_id": 7, "bbox": box()}],
        4: [{"track_id": 7, "bbox": box()}],
    }
    predictions = {
        1: [{"track_id": 1, "bbox": box()}],
        4: [{"track_id": 1, "bbox": box()}],
    }
    assert evaluate_tracking(ground_truth, predictions)["fragmentations"] == 1


def test_load_cvat_mot_file(tmp_path):
    annotation = tmp_path / "gt.txt"
    annotation.write_text(
        "1,5,10,20,30,40,1,1,0.9\n"
        "2,5,10,20,30,40,0,1,0.9\n",
        encoding="utf-8",
    )
    frames = load_mot_file(annotation)
    assert list(frames) == [1]
    assert frames[1][0]["track_id"] == 5
    assert frames[1][0]["bbox"] == (10.0, 20.0, 40.0, 60.0)
