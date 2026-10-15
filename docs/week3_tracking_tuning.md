# Task 2: Trajectory Visualization and Tracker Tuning

## 1. Objective

The objective of this task was to visualize object trajectories, tune ByteTrack parameters using sample video clips, and test the handling of lost and removed tracks.

## 2. Trajectory Visualization

Updated `cv_worker/week2_tracking_demo.py` to display object trajectories.

- Maintained a history of up to 100 previous positions for each tracked object.
- Used magenta trajectory lines with a thickness of 3 pixels.
- Applied anti-aliasing to improve visual quality.

## 3. Tracker Improvements

Updated `cvcore/tracking/bytetrack.py`.

- Preserved class compatibility when matching tracks with detections.
- Added a center-distance fallback when IoU matching is insufficient.
- Added normalized center-distance matching based on object height.
- Prevented incompatible track-detection pairs from matching.
- Tested recovery after temporary detection loss.
- Tested removal of tracks after the configured timeout.

Identity switches may still occur when similar objects are close together because the tracker does not use appearance-based Re-Identification.

## 4. Parameter Tuning

Final recorded experiment: `video 1.mp4`

| Parameter | Value |
|---|---:|
| Detection confidence | 0.30 |
| Track threshold | 0.50 |
| Low detection threshold | 0.10 |
| Match threshold | 0.50 |
| Maximum lost-track duration | 40 frames |
| Processed frames | 150 |
| Unique track IDs observed | 17 |
| Processing FPS | 3.32 |

Calibration results: `docs/week3_calibration_video_1_exp5.json`

Output video: `cv_worker/outputs/week3/tracked_video_1_exp5.avi`

The selected configuration produced an acceptable visual result during manual review. Unique track IDs do not independently measure identity switches.

## 5. Testing

Command executed:

`.\cv_worker\.venv\Scripts\python.exe -m pytest .\cvcore\tracking -v`

Result: 20 tests passed.

The tests covered tracker interfaces, trajectories, association, object movement, temporary detection loss, and track removal.

## 6. Files Changed

- `cv_worker/week2_tracking_demo.py`
- `cvcore/tracking/bytetrack.py`
- `cvcore/tracking/test_bytetrack.py`
- `docs/week3_calibration_video_1_exp5.json`

## 7. Git and Version Control

Branch: `feature/baraa-w3-trajectories`

Commit: `139dc66`

Commit message: `feat: add trajectory tuning and tracking improvements`

The changes were committed and pushed to GitHub. They have not been merged into `main`.

## 8. Limitations

- Processing performance depends on the available hardware.
- Identity switches may still occur.
- The reported results represent one recorded experiment, not a comprehensive benchmark across all videos.

## 9. Conclusion

The task implemented trajectory overlays, improved track-to-detection association, evaluated tracker parameters on sample videos, and tested lost and removed track behavior. All 20 tracking tests passed, and the code and calibration results were pushed to the dedicated feature branch.
