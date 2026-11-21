import numpy as np
import pytest

from cvcore.detection import yolo
from cvcore.detection.yolo import YOLODetector


class FakeYOLO:
    last_kwargs = None

    def __init__(self, model):
        self.model = model
        self.task = "detect"

    def predict(self, **kwargs):
        type(self).last_kwargs = kwargs

        class Result:
            boxes = None

        return [Result()]


def test_yolo_detector_defaults_to_640_inference_size(monkeypatch):
    monkeypatch.setattr(yolo, "YOLO", FakeYOLO)
    detector = YOLODetector(model="yolov8n.pt")

    detector.detect(np.zeros((8, 8, 3), dtype=np.uint8), camera_id="cam-01")

    assert detector.inference_size == 640
    assert FakeYOLO.last_kwargs["imgsz"] == 640


def test_yolo_detector_forwards_configured_inference_size(monkeypatch):
    monkeypatch.setattr(yolo, "YOLO", FakeYOLO)
    detector = YOLODetector(model="yolov8n.pt", imgsz=320)

    detector.detect(np.zeros((8, 8, 3), dtype=np.uint8), camera_id="cam-01")

    assert detector.inference_size == 320
    assert FakeYOLO.last_kwargs["imgsz"] == 320


@pytest.mark.parametrize("imgsz", (0, -1, 1.5, True, "320"))
def test_yolo_detector_rejects_invalid_inference_size(monkeypatch, imgsz):
    monkeypatch.setattr(yolo, "YOLO", FakeYOLO)
    with pytest.raises(ValueError, match="imgsz"):
        YOLODetector(model="yolov8n.pt", imgsz=imgsz)
