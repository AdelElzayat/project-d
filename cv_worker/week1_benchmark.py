import json
import platform
import time
from importlib.metadata import version
from pathlib import Path

import cv2
import torch
from ultralytics import YOLO


def main():
    root = Path(__file__).resolve().parent.parent
    video_path = root / "videos" / "sample.mp4"

    if not video_path.is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable in this Python environment.")

    model = YOLO(str(root / "yolov8n.pt"))
    capture = cv2.VideoCapture(str(video_path))

    if not capture.isOpened():
        raise RuntimeError("OpenCV could not open the video.")

    settings = {
        "device": 0,
        "imgsz": 640,
        "rect": False,
        "conf": 0.25,
        "iou": 0.7,
        "save": False,
        "show": False,
        "verbose": False,
    }

    model_seconds = 0.0
    read_and_model_seconds = 0.0
    measured_frames = 0

    try:
        # First 10 frames: prepare the model and GPU without timing.
        print("Warming up on 10 frames...")

        for _ in range(10):
            success, frame = capture.read()
            if not success:
                raise RuntimeError("Video ended during warm-up.")

            model.predict(frame, **settings)

        torch.cuda.synchronize(0)

        # Measure the next 300 frames, or stop at the video's end.
        print("Measuring processing speed...")

        for _ in range(300):
            pipeline_start = time.perf_counter()

            success, frame = capture.read()
            if not success:
                break

            torch.cuda.synchronize(0)
            model_start = time.perf_counter()

            model.predict(frame, **settings)

            # Wait until GPU work finishes before stopping the timer.
            torch.cuda.synchronize(0)
            finished = time.perf_counter()

            model_seconds += finished - model_start
            read_and_model_seconds += finished - pipeline_start
            measured_frames += 1

    finally:
        capture.release()

    if measured_frames == 0:
        raise RuntimeError("No frames were available after warm-up.")

    report = {
        "model": "yolov8n.pt",
        "source": "videos/sample.mp4",
        "gpu": torch.cuda.get_device_name(0),
        "cuda_build": torch.version.cuda,
        "python_version": platform.python_version(),
        "imgsz": 640,
        "rect": False,
        "confidence_threshold": 0.25,
        "iou_threshold": 0.7,
        "classes": "all",
        "warmup_frames": 10,
        "measured_frames": measured_frames,
        "model_call_fps": round(measured_frames / model_seconds, 2),
        "read_plus_predict_fps": round(
            measured_frames / read_and_model_seconds, 2
        ),
        "average_model_call_ms": round(
            1000 * model_seconds / measured_frames, 2
        ),
        "packages": {
            name: version(name)
            for name in (
                "torch", "torchvision", "ultralytics",
                "opencv-python", "numpy"
            )
        },
    }

    output_path = root / "docs" / "week1_benchmark.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8",
    )

    print(json.dumps(report, indent=2))
    print(f"\nReport saved to: {output_path}")


if __name__ == "__main__":
    main()