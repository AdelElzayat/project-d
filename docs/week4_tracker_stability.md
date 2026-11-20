# Week 4 - Tracker Stability Runs and Redis Worker Agent

## Scope

One clip is available: `video-sample.mp4`, 647 frames, 12 fps, 768x432. It is
annotated in CVAT and used for tuning, so it is a **demo/tuning clip, not a
held-out evaluation clip**. Every number below was produced by the commands in
"Reproduction" on this clip with CPU inference.

This revision replaces the first draft of this document. That draft reported a
baseline with 400 detector detections and a `match_thresh` sweep with "no
effect". Both were measured while association was broken and while non-person/
car detections were scored against person/car ground truth, so they have been
withdrawn and re-measured.

## Changes made in this revision

- Fixed tracker association: `ByteTracker._match` passed
  `max(cost_limit, 0.99)` to the assignment step, so any detection passed the
  IoU gate as long as the centre-distance fallback accepted it. `match_thresh`
  had no real effect. The assignment now uses `cost_limit` and the fallback
  cost is the normalized centre distance, so `match_thresh` is a real
  association quality bar. A regression test covers `IoU 0.33` at
  `match_thresh` 0.4 (match) and 0.95 (no match).
- Evaluation now follows `docs/week3_annotation_guide.md`: detections are
  limited to classes 0 (`person`) and 2 (`car`), matching is class-aware, and
  CVAT class IDs 1/2 are mapped to 0/2 (`--class-map 1:0,2:2`).
- Metrics now include IDF1, identity switches per ground-truth trajectory,
  fragmentations per ground-truth trajectory, and unique IDs per ground-truth
  track. Absolute ID-switch counts alone reward dropping objects.
- Tuning and production share one source of truth: `cvcore/tracking/settings.py`
  (`TrackerSettings`) and `cvcore/detection/settings.py` (`DetectorSettings`).
  `cv_worker/worker.py` exposes `--track-thresh`, `--low-thresh`,
  `--match-thresh`, `--max-time-lost`, `--classes`, and uses the same detector
  wrapper as the sweep. The sweep imports the same defaults, so "tuned" and
  "running" are the same configuration.
- The Redis agent uses the worker's real parser (`cv_worker/worker_cli.py`)
  instead of scraping flag names from source text.

## Ground truth

- `cv_worker/annotations/video-sample/gt/gt.txt`
- `cv_worker/annotations/video-sample/gt/labels.txt`
- 330 boxes, 6 track IDs, frames 28-601, classes `person` (CVAT 1) and `car`
  (CVAT 2), mapped to model classes 0 and 2.
- Only 257 of the 574 frames in that range contain a box (1.28 boxes per frame
  on average), so the clip is sparse and the sample is small.

## Baseline configuration

| Setting | Value |
|---|---:|
| Model | yolov8n.pt |
| Device | cpu |
| Detection confidence | 0.30 |
| Classes | 0, 2 |
| track_thresh | 0.50 |
| low_thresh | 0.10 |
| match_thresh | 0.50 |
| max_time_lost | 40 |
| IoU threshold | 0.50 |
| Frame rate | 12 fps |

| Metric | Result |
|---|---:|
| Frames | 647 |
| Detector detections (classes 0/2) | 288 |
| Predicted boxes | 251 |
| Unique track IDs | 11 |
| Ground-truth boxes | 330 |
| Matched ground-truth boxes | 181 |
| Recall at IoU 0.50 | 0.5485 |
| ID switches | 0 |
| Fragmentations | 8 |
| IDF1 | 0.6231 |
| ID switches per GT trajectory | 0.0000 |
| Fragmentations per GT trajectory | 1.3333 |
| Unique IDs per GT track | 1.8333 |
| Inference FPS (CPU) | 24.387 |

## Parameter sweep

27 configurations: `track_thresh` (0.40, 0.50, 0.60) x `match_thresh` (0.40,
0.50, 0.60) x `max_time_lost` (20, 40, 60). Detection confidence, low
threshold, classes and IoU threshold were fixed. `max_time_lost` produced
identical metrics at 20, 40 and 60 for all nine track/match pairs, so it is
collapsed below. The full 27 rows are in `docs/week4_sweep_summary.csv`.

| track_thresh | match_thresh | Unique IDs | Recall | ID switches | Fragmentations | IDF1 | IDs / GT track |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.40 | 0.40 | 12 | 0.5909 | 4 | 11 | 0.6444 | 2.0000 |
| 0.40 | 0.50 | 12 | 0.5909 | 2 | 11 | 0.6277 | 2.0000 |
| 0.40 | 0.60 | 12 | 0.5909 | 2 | 11 | 0.6377 | 2.0000 |
| 0.50 | 0.40 | 11 | 0.5485 | 0 | 8 | 0.6231 | 1.8333 |
| 0.50 | 0.50 | 11 | 0.5485 | 0 | 8 | 0.6231 | 1.8333 |
| 0.50 | 0.60 | 11 | 0.5485 | 1 | 8 | 0.6024 | 1.8333 |
| 0.60 | 0.40 | 8 | 0.5242 | 0 | 7 | 0.6168 | 1.3333 |
| 0.60 | 0.50 | 8 | 0.5242 | 0 | 7 | 0.6168 | 1.3333 |
| 0.60 | 0.60 | 8 | 0.5242 | 1 | 7 | 0.5955 | 1.3333 |

## Selected candidate

Selection rule, in order: fewest ID switches, fewest fragmentations, then
highest IDF1 and recall. This matches the task, which is tracker stability, not
raw detections.

Selected: `track_thresh=0.50, low_thresh=0.10, match_thresh=0.50,
max_time_lost=40`, which is the row above and is now the default in
`TrackerSettings` and therefore in `worker.py`.

Why not the neighbours:

- `track_thresh=0.60` gives the best ID economy (8 IDs for 6 tracks, 1.33 per
  track) and 7 fragmentations, but loses 2.4 points of recall and 0.6 points of
  IDF1. Fewer IDs here comes from dropping objects, not from better identity
  handling.
- `track_thresh=0.40` gains 4.2 points of recall, but produces 12 IDs for 6
  tracks, 11 fragmentations, and 2-4 ID switches.
- The first draft selected `track_thresh=0.60` from absolute ID-switch counts
  alone. That conclusion is withdrawn.

## Findings

1. `match_thresh` was inert before this revision. The sweep now shows an
   effect at `track_thresh=0.50` (0 switches at 0.40/0.50, 1 at 0.60). The
   regression test is the stronger proof, because this clip is small.
2. Class filtering matters. Dropping truck/bus/motorcycle detections removed
   112 of the previous 400 detections (288 remain). The earlier recall of
   0.6121 was inflated by non-person/car boxes matching person/car ground
   truth; the protocol-compliant value is 0.5485.
3. `max_time_lost` is not exercised by this clip: no ground-truth object is
   missing for 20 frames or more. A synthetic gap test shows the parameter does
   work (`lost=20` evicts a 30-frame gap and assigns a new ID, `lost=40`
   recovers the old ID), so the flat sweep is a property of the clip.
4. Identity is still not stable enough: 11 predicted IDs for 6 objects and 8
   fragmentations. This tracker has no appearance model, so crossing and
   similarly sized objects are the likely cause. That is the Week 8 BoT-SORT
   comparison, not a tuning fix.

## Redis worker agent

`cv_worker/redis_worker_agent.py` listens on `worker:commands` and publishes on
`worker:status`.

Commands are JSON objects with `action` (`start`, `stop`, `stop_all`,
`status`) and a `camera_id`. `start` requires `source` (file path, RTSP URL, or
camera index) and accepts an `options` object with `model`, `device`,
`confidence`, `classes`, `max_frames`, `redis_url`, `mjpeg_host`,
`track_thresh`, `low_thresh`, `match_thresh`, `max_time_lost`. One process per
camera, idempotent start, `restart: true` to replace a pipeline.

Operational behaviour added in this revision:

- Always passes `--exit-on-end` and defaults `--max-frames` to 0, so a file
  pipeline processes the whole clip and exits instead of freezing at frame 120
  and holding its port forever.
- `worker.py` now accepts a camera index, a URL, or a file path, and only
  requires an existing file for file paths.
- `worker:running:<camera>` holds the owner for 60 seconds, refreshed while the
  agent runs. A restarted agent will not start a duplicate pipeline for a
  camera that is still alive, and the key is deleted on stop or exit.
- The child starts in its own session and stops via its process group, with
  SIGTERM then SIGKILL after `--stop-timeout`.
- Camera log files rotate at 5 MB (`<camera>.log.1`).
- A lost Redis connection is retried instead of stopping every camera.
- Status messages redact URL credentials and never include the raw command with
  credentials.
- `status` publishes the list of running cameras with pid, port, redacted
  source, and start time.

End-to-end smoke test on this machine with a real Redis instance and the real
worker:

- Two start commands (`smoke-a`, `smoke-b`) produced two pipelines on ports
  8800 and 8801, with separate logs and 3 processed frames each.
- Both children exited with code 0 because `--exit-on-end` was passed.
- `worker:running:*` was empty after exit, and no worker process was orphaned.
- A stop command after exit reported `not_running`.
- SIGTERM to the agent exited with code 0 and left no children behind.

Not validated: a real `rtsp://` source or a physical camera. The code path
exists and is covered by the shared parser, but there was no camera or NVR
available for this run.

## Automated tests and CI

- `python -m ruff check contracts cvcore cv_worker`: clean.
- `python -m pytest cvcore cv_worker -q`: 63 passed.
- `.github/workflows/ci.yml` now runs `pytest cvcore cv_worker`, so the new
  metrics and agent tests are enforced instead of only existing locally.
- New tests cover the `match_thresh` regression, class-aware matching, the
  CVAT class map, IDF1 and normalized rates, and the agent contract: exit-on-
  end, tracker options, source validation, registry blocking, credential
  redaction, and restart.

## Reproduction

```bash
python -m cv_worker.tracker_stability \
  --videos videos \
  --annotations cv_worker/annotations \
  --model yolov8n.pt \
  --manifest docs/week4_clip_manifest.csv \
  --output cv_worker/outputs/week4_stability \
  --sweep

python -m cv_worker.worker \
  --source videos/video-sample.mp4 \
  --max-frames 5 --exit-on-end --device cpu --port 8799

python -m cv_worker.redis_worker_agent --project-root . --port-start 8800 --verbose
```

Start and stop commands:

```bash
redis-cli publish worker:commands '{"action":"start","camera_id":"cam-1","source":"videos/video-sample.mp4","options":{"max_frames":0}}'
redis-cli publish worker:commands '{"action":"stop","camera_id":"cam-1"}'
redis-cli publish worker:commands '{"action":"status"}'
redis-cli subscribe worker:status
```

## CVAT and clip selection status

- The MOT 1.1 export for the tuning clip is committed. The YOLO 1.1 export is
  not, so detection mAP cannot be computed yet.
- `cv_worker/annotations/video-sample/gt/labels.txt` lists `person` and `car`,
  but the export numbers them 1 and 2. The sweep maps 1 to 0 and 2 to 2 with
  `--class-map`. Re-exporting with 0/2, or keeping this explicit map, is a team
  decision.
- `docs/week4_clip_manifest.csv` now records source, fps, resolution, frame
  count, annotation version, role and status. `video-sample.mp4` is
  `demo_tuning`. `video 2.mp4` and `video 3.mp4` are selected as independent
  evaluation clips and are marked `planned_not_annotated`; `video 1.mp4` must
  not be reused because it was already used for tuning in Week 3.
- A CVAT instance or account is not recorded in this repository. The annotation
  workflow and export requirements are in `docs/week3_annotation_guide.md`;
  whoever owns the CVAT project should add the instance URL and account owner
  to the clip manifest before evaluation annotation starts.

## Remaining limitations

- Tuning and evaluation still use the same clip. No independent evaluation
  clip is annotated yet.
- The clip has 330 ground-truth boxes over 257 frames, so differences of 1-2
  switches are within noise.
- Recall here is ground-truth box recall from the tracking output; it mixes
  detector misses and track misses and is not a detection mAP.
- CPU only; no GPU run in this revision.
- `rtsp://` and camera-index sources are implemented but untested against real
  hardware.
- BoT-SORT versus ByteTrack is a Week 8 deliverable. It needs an adapter that
  feeds the Ultralytics tracker from `cvcore` detections and returns
  `FrameResult`, because the current tracker is our own implementation and not
  a drop-in Ultralytics tracker.

## Week 6 stability re-run (recorded evidence)

During the Week 6 audit/remediation the existing stability tool was re-run on
the one annotated clip against the committed MOT ground truth. The raw output
is committed as `docs/week6_tracker_stability_summary.csv`.

Command (from the repository root, Python 3.13.15 / `cv_worker/.venv`):

```powershell
py -m cv_worker.tracker_stability `
  --videos cv_worker\videos `
  --annotations <temp-dir>\annotations `
  --output <temp-dir>\output `
  --model yolov8n.pt --device cpu
```

Result for `sample.mp4`: 7 unique predicted IDs, **0 ID switches and 0
fragmentations**, 596 frames at 12 fps, 416 detector detections producing 406
predicted detections. However only 4 of 330 ground-truth detections matched
(recall **1.2%**). That recall is far too low to treat the 0/0 result as proof
of an ID-stability fix; it most likely reflects a narrow/garbage matching
window on this small clip. The second clip (`sample2.mp4`) had no ground truth
and is reported as `missing_ground_truth_annotations`.

Conclusion: this run is evidence that the tooling still executes and that the
fragmentation regression tests pass, but it does **not** overturn finding 4
above (identity is still not stable enough) and does not substitute for the
independent, annotated evaluation clips that remain externally blocked.
