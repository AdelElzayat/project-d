from dataclasses import dataclass

MODEL_SIZE_FILES = {
    "n": "yolov8n.pt",
    "s": "yolov8s.pt",
    "m": "yolov8m.pt",
}


@dataclass(frozen=True)
class DetectorSettings:
    confidence: float = 0.30
    classes: tuple[int, ...] | None = (0, 2)
    frame_skip: int = 0
    resolution: tuple[int, int] | None = None
    model_size: str = "n"
