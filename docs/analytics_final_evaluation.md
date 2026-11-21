# Analytics Final Evaluation and Freeze

## Scope and evidence

- Date: 2026-11-21
- Code state: commit `fd70747`
- Manual ground truth: `cv_worker/annotations/video-sample/gt/gt.txt`, class map
  `1:0,2:2`, 330 boxes over 257 annotated frames (frames 28-601), 6 trajectories.
- Clip role: `demo_tuning` in `docs/week4_clip_manifest.csv`. The numbers below
  are tuning-clip evidence and must not be reported as held-out evaluation
  results. `video 2.mp4` and `video 3.mp4` remain `pending` in
  `docs/week5_evaluation_ground_truth_counts.csv`; W6-012 in
  `docs/week6_bug_log.md` still owns that external blocker.

## Count comparison against manual ground truth

The evaluation ran all 647 frames of `cv_worker/videos/sample2.mp4` (12 fps)
with the committed defaults: `yolov8n.pt`, confidence `0.30`, classes `0,2`,
CPU inference at 640 px, ByteTrack `track_thresh=0.50`, `low_thresh=0.10`,
`match_thresh=0.50`, `max_time_lost=40`, and one `AnalyticsEngine` session
driven by frame time. The comparison metric is cumulative unique track IDs;
final-frame current counts are zero because every track has left the frame.

| Class | Manual GT unique tracks | Pipeline unique tracks | Delta | Ratio |
|---|---:|---:|---:|---:|
| person (`0`) | 4 | 9 | +5 | 2.25 |
| car (`2`) | 2 | 2 | 0 | 1.00 |
| Total | 6 | 11 | +5 | 1.83 |

Corroborating baseline in `docs/week4_sweep_summary.csv` (`r013`): 251 predicted
detections, 11 unique IDs, 0 ID switches, 8 fragmentations, IDF1 `0.6231`, and
recall at IoU 0.5 of `0.5485`. The car count matches ground truth exactly. The
person overcount is explained by over-segmentation of person tracks (8
fragmentations, 0 ID switches), not by identity swaps. Counting accuracy is
therefore limited by tracker continuity rather than by the analytics counting
logic, so no counting-rule change is justified by this evidence.

## Final line and zone rule tuning

| Rule | Final setting | Evidence |
|---|---|---|
| Line crossing | `in` is negative-to-positive signed side against the ordered endpoints, `out` is positive-to-negative, `both` emits either. The movement segment must intersect the finite line segment. | `docs/week4_line_zone_dwell_task.md`, `test_line_crossing_emits_in_event_for_negative_to_positive_side`, `test_line_direction_filters_crossings_and_segment_must_be_intersected` |
| Crossing deduplication | 5000 ms default grace, overridden by `ZoneConfig.cooldown_ms`; state isolated by camera, zone, and track. | `_DEFAULT_CROSSING_GRACE_SECONDS`, `test_line_crossings_are_suppressed_during_grace_window_then_allowed`, `test_line_cooldown_can_be_overridden_per_zone`, `test_events_are_isolated_by_camera_and_reset_clears_rule_state` |
| Zone entry and exit | Polygon boundary counts as inside; events fire only on observed transitions. | `test_zone_entry_and_exit_are_emitted_only_on_transitions`, `test_polygon_boundary_counts_as_inside_for_zone_entry` |
| Dwell | `threshold` is seconds; `DWELL_STARTED` fires at the first observed frame at or after the threshold, `DWELL_ENDED` on a later observed exit; elapsed frame time is reported in metadata. | `test_dwell_events_use_frame_time_and_emit_end_after_threshold`, `test_dwell_below_threshold_emits_no_events_on_exit` |
| Count and occupancy | Threshold comes from `ZoneConfig`; zone counts are grouped by class; one event is emitted until the count drops below the threshold; cooldown is configurable. | `test_zone_counts_are_grouped_by_class_and_camera`, `test_count_rule_emits_one_event_until_count_drops_below_threshold`, `test_unusual_count_rule_emits_count_event_with_metadata`, `test_count_rule_supports_occupancy_threshold` |
| Geometry | Line and polygon coordinates are supplied per camera through `ZoneConfig`; the analytics core stores no hardcoded geometry. | `contracts/zone_events.py`, `cv_worker/worker.py` |

Decision: the implemented behavior above is final. The count comparison does
not support changing grace, direction, boundary, dwell, or count semantics, and
geometry remains deployment configuration, so this task makes no analytics code
changes.

## Freeze

- Analytics code is frozen at `fd70747`.
- Frozen scope: `cvcore/analytics/engine.py`, `cvcore/analytics/test_engine.py`,
  `cvcore/rules/engine.py`, `cvcore/rules/test_engine.py`,
  `contracts/analytics.py`, `contracts/zone_events.py`.
- Freeze gate: `python -m pytest -q ../cvcore/analytics ../cvcore/rules` from
  `cv_worker/` with the CV environment active, recorded as `65 passed`.
- Change control: behavior changes require review by the Analytics owner and
  QA as defined in `README.md`. Held-out count results can be appended to this
  record once the source videos and CVAT access are available, without
  changing frozen code.

## Limitations

- The comparison uses the annotated tuning clip, so it validates counting
  behavior and rule settings only; it is not a held-out evaluation score.
- Two ground-truth trajectories contain negative reference-point x coordinates
  because their boxes are clipped at the frame edge. Zone analytics requires
  non-negative image coordinates, so line/zone semantics were verified with the
  deterministic unit tests above rather than by replaying those two GT tracks.
