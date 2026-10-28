from dataclasses import dataclass


@dataclass(frozen=True)
class DetectorSettings:
    confidence: float = 0.30
    classes: tuple[int, ...] | None = (0, 2)
