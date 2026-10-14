from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol, Union

from contracts.detection import Detection

if TYPE_CHECKING:
    from contracts.tracking import FrameResult


class Tracker(Protocol):
    def update(
        self, detections: Union[Sequence[Detection], Sequence[dict]], camera_id: str = ""
    ) -> "FrameResult":
        ...

    def reset(self) -> None:
        ...
        