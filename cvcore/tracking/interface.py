from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

from contracts.detection import Detection

if TYPE_CHECKING:
    from contracts.tracking import FrameResult


class Tracker(Protocol):
    def update(
        self, detections: Sequence[Detection] | Sequence[dict], camera_id: str = ""
    ) -> "FrameResult":
        ...

    def reset(self) -> None:
        ...
        