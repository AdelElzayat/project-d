from typing import Protocol

from contracts.tracking import FrameResult


class Tracker(Protocol):
    def update(self, detections: list[dict]) -> FrameResult:
        ...

    def reset(self) -> None:
        ...
        