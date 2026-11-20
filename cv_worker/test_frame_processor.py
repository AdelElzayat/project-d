import numpy as np
import pytest

from contracts.detection import Detection
from cv_worker.frame_processor import (
    crop_frame,
    parse_crop,
    parse_resolution,
    resize_frame,
    scale_detections,
    translate_detections,
)


def test_parse_crop_accepts_region():
    assert parse_crop(" 2, 3, 40, 30 ") == (2, 3, 40, 30)


@pytest.mark.parametrize(
    "value",
    [None, "", "1,2,3", "1,2,3,4,5", "a,2,3,4", "-1,2,3,4", "1,2,0,4"],
)
def test_parse_crop_rejects_invalid_values(value):
    if value is None or not value.strip():
        assert parse_crop(value) is None
    else:
        with pytest.raises(ValueError):
            parse_crop(value)


def test_crop_frame_returns_requested_region():
    frame = np.arange(4 * 5 * 3, dtype=np.uint8).reshape(4, 5, 3)

    cropped = crop_frame(frame, (1, 2, 3, 2))

    assert cropped.shape == (2, 3, 3)
    assert np.array_equal(cropped, frame[2:4, 1:4])


def test_crop_frame_rejects_region_outside_frame():
    with pytest.raises(ValueError, match="exceeds frame size"):
        crop_frame(np.zeros((4, 4, 3), dtype=np.uint8), (2, 2, 4, 4))


def test_parse_resolution_accepts_dimensions():
    assert parse_resolution(" 1280x720 ") == (1280, 720)
    assert parse_resolution("640,360") == (640, 360)
    assert parse_resolution(None) is None


@pytest.mark.parametrize("value", ["1280", "1x2x3", "axb", "0x720", "1280x-1"])
def test_parse_resolution_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        parse_resolution(value)


def test_resize_frame_uses_requested_resolution():
    frame = np.zeros((4, 5, 3), dtype=np.uint8)
    assert resize_frame(frame, (10, 8)).shape == (8, 10, 3)
    assert resize_frame(frame, (5, 4)) is frame


def test_scale_detections_maps_boxes_back_to_original_size():
    detections = [
        Detection(
            camera_id="cam-01",
            class_id=0,
            confidence=0.9,
            bbox=(10.0, 20.0, 30.0, 40.0),
        )
    ]

    scaled = scale_detections(detections, (100, 100), (200, 50))

    assert scaled[0].bbox == (20.0, 10.0, 60.0, 20.0)
    assert detections[0].bbox == (10.0, 20.0, 30.0, 40.0)


def test_translate_detections_moves_boxes_to_full_frame():
    detections = [
        Detection(
            camera_id="cam-01",
            class_id=0,
            confidence=0.9,
            bbox=(1.0, 2.0, 5.0, 6.0),
        )
    ]

    translated = translate_detections(detections, (10, 20, 30, 40))

    assert translated[0].bbox == (11.0, 22.0, 15.0, 26.0)
    assert detections[0].bbox == (1.0, 2.0, 5.0, 6.0)
