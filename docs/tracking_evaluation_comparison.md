# Tracking Evaluation Comparison

## Scope

This record compares tracker identity/performance evidence for the clips available in this checkout and records speed-versus-reference status as requested for the evaluation report.

- Date: 2026-11-21
- Environment: Windows, Python 3.13.15 (`cv_worker/.venv`), `ultralytics==8.4.174`, `yolov8n.pt`, CPU, OpenCV 5.0.0, NumPy 2.5.3
- Annotated clip (MOT ground truth): `cv_worker/annotations/video-sample/gt/gt.txt` with class map `1:0,2:2` (330 boxes, 6 trajectories, 257 annotated frames over frames 28-601). The annotation frame count/resolution match `cv_worker/videos/sample2.mp4` (647 frames, 768x432, 12 fps), as noted in `docs/detection_evaluation.md`.
- Sample clips tested: `cv_worker/videos/sample2.mp4` (annotated via `video-sample` GT) and `cv_worker/videos/sample.mp4` (596 frames, 768x432, 12 fps, no ground-truth annotations in this checkout).

## Metrics and tooling

- ID switches and IDF1: computed with `cv_worker.tracking_metrics.evaluate_tracking(..., iou_threshold=0.5, match_classes=True)`.
- MOTA / TrackEval: **not computed**. `trackeval` and `motmetrics`/`py-motmetrics` are not installed in `cv_worker/.venv` and `python -m trackeval` is unavailable, so a TrackEval run could not be executed cleanly in this environment.
- Custom ByteTrack baseline (project tracker): `python -m cv_worker.tracker_stability` using `cvcore.tracking.bytetrack.ByteTracker` defaults (`track_thresh=0.50`, `low_thresh=0.10`, `match_thresh=0.50`, `max_time_lost=40`), detector `yolov8n.pt`, confidence `0.30`, classes `0,2`, class map `1:0,2:2`, device `cpu`.
- BoT-SORT vs ByteTrack comparison runs: Ultralytics `YOLO("yolov8n.pt").track(...)` with `tracker="bytetrack.yaml"` and `tracker="botsort.yaml"` (Ultralytics default configs: `track_high_thresh=0.25`, `track_low_thresh=0.1`, `new_track_thresh=0.25`, `track_buffer=30`, `match_thresh=0.8`, `fuse_score=True`; BoT-SORT defaults include `with_reid=False`, `gmc_method=sparseOptFlow`), same detector/model settings as above (`conf=0.3`, `classes=[0,2]`, `device="cpu"`, `persist=True`). Identity metrics on the annotated clip were evaluated from Ultralytics track IDs with the same `evaluate_tracking` protocol.

## Annotated clip results (`sample2.mp4` / `video-sample` GT)

| Tracker | Frames | Processing FPS | Predicted detections | Unique IDs | GT boxes | Matched GT | Recall@0.5 | ID switches | Fragmentations | IDF1 | ID switches / GT traj | Frag / GT traj |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Custom ByteTrack (`cvcore`, tracker_stability baseline) | 647 | 14.548 | 251 | 11 | 330 | 181 | 0.5485 | 0 | 8 | 0.6231 | 0.0000 | 1.3333 |
| Ultralytics ByteTrack (`bytetrack.yaml`) | 647 | 18.820 | 266 | 9 | 330 | 213 | 0.6455 | 1 | 4 | 0.7114 | 0.1667 | 0.6667 |
| Ultralytics BoT-SORT (`botsort.yaml`, ReID off) | 647 | 20.089 | 270 | 10 | 330 | 210 | 0.6364 | 1 | 6 | 0.6967 | 0.1667 | 1.0000 |

Notes:
- All three runs are CPU, single-clip measurements on a small annotated/tuning clip (6 GT trajectories), so differences of 1 switch/ID are within noise and not statistically strong.
- On this annotated clip, Ultralytics ByteTrack and BoT-SORT both produced 1 ID switch (vs 0 for custom ByteTrack) but higher recall/IDF1 and fewer fragmentations than the custom baseline under the tested settings; Ultralytics ByteTrack had the best IDF1 (0.7114) and fewest fragmentations (4), while Ultralytics BoT-SORT was slightly faster in this run.
- MOTA was not produced because TrackEval could not be run cleanly (dependency unavailable).

## Sample clip without ground truth (`sample.mp4`)

| Tracker | Frames | Source FPS | Processing FPS | Elapsed (s) | Predicted detections | Unique IDs | GT-based metrics |
|---|---:|---:|---:|---:|---:|---:|---|
| Custom ByteTrack (`cvcore`, tracker_stability) | 596 | 12.0 | 5.799 | n/a (not recorded by tool) | 406 | 7 | unavailable (no annotations) |
| Ultralytics ByteTrack (`bytetrack.yaml`) | 596 | 12.0 | 7.681 | 77.589 | 396 | 7 | unavailable (no annotations) |
| Ultralytics BoT-SORT (`botsort.yaml`, ReID off) | 596 | 12.0 | 9.309 | 64.021 | 397 | 7 | unavailable (no annotations) |

Notes:
- `cv_worker/annotations` contains no ground truth for `sample.mp4`; `tracker_stability` reports `missing_ground_truth_annotations`. ID switches, IDF1, and MOTA cannot be evaluated for this clip without annotations.
- Ultralytics BoT-SORT was faster than Ultralytics ByteTrack on this clip in the measured run (9.309 vs 7.681 processing FPS) with similar detection/ID counts; this is an operational observation, not an identity-quality result.

## BoT-SORT vs ByteTrack comparison summary

- **Annotated sample (`sample2.mp4`)**: Ultralytics ByteTrack and BoT-SORT were close (1 ID switch each). ByteTrack achieved higher IDF1 (0.7114 vs 0.6967), higher recall (0.6455 vs 0.6364), and fewer fragmentations (4 vs 6). BoT-SORT achieved slightly higher processing FPS (20.089 vs 18.820) in this run. Neither shows a clear identity-stability advantage on this single small clip.
- **Unannotated sample (`sample.mp4`)**: BoT-SORT ran faster (9.309 vs 7.681 processing FPS) with nearly identical predicted detections and unique IDs; identity metrics could not be compared because ground truth is unavailable.
- **Overall**: No tracker is conclusively superior on the available evidence. A fair BoT-SORT-vs-ByteTrack identity comparison requires the same evaluation protocol/config alignment and independent annotated clips (see limitations).

## Speed against known reference speed

- Speed estimation **is implemented** in this codebase. `cv_worker/speed_calibration.py`
  provides `SpeedEstimator`, `SpeedCalibration`, and `load_calibration()`; the
  implementation was added in commit `9f11dfb` on 2026-11-20, before this record
  was written. `cv_worker/worker.py` constructs the estimator when
  `--speed-calibration` is supplied (lines 32 and 234-238) and updates it per
  frame (lines 440-446).
- `docs/week5_speed_calibration.md` defines the validation method: bottom-centre
  reference point, homography/scale mapping to the ground plane, a five-sample
  window, and known-speed targets of <=10% relative and <=1.5 km/h absolute.
- A known-reference-speed check now exists at
  `cv_worker/test_speed_reference.py`. It replays synthetic straight-line motion
  at 5, 20, 45, and 60 km/h through the real `SpeedEstimator` and asserts that
  the reported real-world speed meets both tolerances. Supporting coverage is
  in `cv_worker/test_speed_calibration.py`.
- Real-clip speed validation is still unavailable: no per-clip homography,
  reference measurements, or known ground-truth speeds exist for `sample.mp4`
  or `sample2.mp4`. No real-clip speed figure is reported. The blocker is
  missing calibration/reference data, **not** a missing implementation.

## Limitations and blockers

- Only one annotated clip is available (`video-sample` / `sample2.mp4`), and it is documented as a demo/tuning clip rather than held-out evaluation data.
- `sample.mp4` has no MOT ground truth in `cv_worker/annotations`, preventing ID-switch/IDF1/MOTA evaluation on that clip.
- TrackEval is not installed/configured in this environment, so MOTA (and TrackEval-native IDF1/HOTA/etc.) could not be run cleanly.
- Ultralytics tracker runs used Ultralytics default tracker configs; custom ByteTrack uses project defaults/tuning. Comparisons across different tracker implementations/configs should be interpreted cautiously.
- Speed validation against a known reference speed is covered by deterministic synthetic-reference tests (`cv_worker/test_speed_reference.py`); real-clip validation remains blocked by missing per-clip calibration/reference data.
- Additional independent annotated clips (`video 2.mp4`, `video 3.mp4`) remain planned/not annotated per `docs/week4_clip_manifest.csv` and `docs/week5_evaluation_annotation.md`.
