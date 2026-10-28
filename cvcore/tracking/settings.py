from dataclasses import dataclass


@dataclass(frozen=True)
class TrackerSettings:
    track_thresh: float = 0.50
    low_thresh: float = 0.10
    match_thresh: float = 0.50
    max_time_lost: int = 40
