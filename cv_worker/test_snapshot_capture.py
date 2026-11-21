from pathlib import Path

import numpy as np

from cv_worker.snapshot_capture import SnapshotCapture


def test_save_writes_image_and_returns_path_relative_to_root(tmp_path):
    root = tmp_path / "snapshots"
    capture = SnapshotCapture(root)

    saved = capture.save(
        np.zeros((4, 4, 3), dtype=np.uint8), "camera_1", 12, "evt-1"
    )

    assert saved is not None
    assert not Path(saved).is_absolute()
    assert Path(saved).parts[0] == "camera_1"
    assert saved.endswith("_frame12_evt-1.jpg")
    assert (root / saved).is_file()
