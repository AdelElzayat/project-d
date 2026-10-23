# Week 4 - Tracker Stability Runs and Redis Worker Agent

## Scope

Only one 647-frame video prefix (`video-sample.mp4`, approximately 12 FPS) was available for this run. Its CVAT MOT 1.1 annotations were used for tuning, so these results are exploratory and are not a held-out evaluation.

Ground truth:
- `cv_worker/annotations/video-sample/gt/gt.txt`
- `cv_worker/annotations/video-sample/gt/labels.txt`
- 330 bounding boxes across 6 tracks.
- Clip role: `demo_tuning`.

## Baseline

Settings: confidence=0.30, track_thresh=0.50, low_thresh=0.10, match_thresh=0.50, max_time_lost=40, CPU.

| Metric | Result |
|---|---:|
| Frames | 647 |
| Detector detections | 400 |
| Predicted boxes | 327 |
| Unique track IDs | 15 |
| Ground-truth boxes | 330 |
| Matched boxes | 202 |
| Recall at IoU 0.50 | 0.6121 |
| ID switches | 4 |
| Fragmentations | 9 |
| Inference FPS | 12.278 |

## Parameter sweep

27 configurations varied track_thresh (0.40, 0.50, 0.60), match_thresh (0.40, 0.50, 0.60), and max_time_lost (20, 40, 60). Detector confidence and low_thresh were fixed.

| track_thresh | Predicted boxes | Unique IDs | Recall | ID switches | Fragmentations |
|---:|---:|---:|---:|---:|---:|
| 0.40 | 360 | 21 | 0.6606 | 12-13 | 11 |
| 0.50 | 327 | 15 | 0.6121 | 4 | 9 |
| 0.60 | 308 | 12 | 0.6000 | 2 | 9 |

Changing max_time_lost had no reported metric effect in this sweep. Most match_thresh changes also had no observed effect on the reported metrics.

## Selected candidate

Candidate settings: track_thresh=0.60, low_thresh=0.10, match_thresh=0.50, max_time_lost=40.

| Metric | Result |
|---|---:|
| Predicted boxes | 308 |
| Unique track IDs | 12 |
| Matched ground-truth boxes | 198 |
| Recall at IoU 0.50 | 0.6000 |
| ID switches | 2 |
| Fragmentations | 9 |
| Inference FPS | 12.189 |

Compared with baseline, ID switches decreased from 4 to 2; fragmentation stayed at 9; recall decreased slightly from 0.6121 to 0.6000. This candidate is not proven to generalize because tuning and evaluation used the same clip.

Outputs: `cv_worker/outputs/week4/`, `cv_worker/outputs/week4_sweep/`, and `cv_worker/outputs/week4_selected/`.

## Redis Worker Agent smoke tests

- Agent listened on `worker:commands` and reported statuses on `worker:status`.
- A start command launched `test-camera` on port 8765; its stop command was processed.
- `test-camera-a` and `test-camera-b` each had separate log files and processed 150 frames.
- The agent reported `test-camera-b` on port 8766.
- Stop commands were sent for both test cameras and the agent logged both as stopped.

These are local smoke tests, not a long-duration concurrency or recovery benchmark. Exit code 1 after process termination does not alone indicate a failed stop command.

## Automated tests

- Worker/tracking-focused tests: 53 passed in 4.86 seconds.
- Backend tests using `backend/.venv`: 4 passed in 5.04 seconds, with one Starlette/httpx deprecation warning.
- Running all tests from the worker environment failed during collection because FastAPI was not installed in that environment; the backend tests passed when run in their separate environment.

## Remaining limitations

- Only one short video prefix was available.
- Ground truth for the complete original video and independent evaluation clips remains outstanding.
- The selected candidate is not an independent performance claim.
- BoT-SORT versus ByteTrack comparison is a Week 8 reporting item and has not been performed here.
- These tests do not establish completion of the full end-to-end application integration checkpoint.
