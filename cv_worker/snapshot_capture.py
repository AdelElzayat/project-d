import re
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np


class SnapshotCapture:
    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)

    def save(
        self,
        frame: np.ndarray,
        camera_id: str,
        frame_id: int,
        event_id: str,
    ) -> str | None:
        safe_camera = re.sub(r"[^A-Za-z0-9_.-]+", "_", camera_id).strip("._") or "camera"
        safe_event = re.sub(r"[^A-Za-z0-9_.-]+", "_", event_id).strip("._") or "event"
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        directory = self.directory / safe_camera
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{timestamp}_frame{frame_id}_{safe_event}.jpg"
        if not cv2.imwrite(str(path), frame):
            return None
        # Store a location relative to the configured snapshot root so the
        # backend can resolve it under its own SNAPSHOT_ROOT (host and
        # container absolute paths differ in Docker).
        # POSIX separators keep the stored value portable when a Windows-hosted
        # worker publishes paths to a Linux backend container.
        return path.relative_to(self.directory).as_posix()
