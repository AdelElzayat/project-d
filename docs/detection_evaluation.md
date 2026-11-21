# Detection Evaluation and Worker Instance Support

## 1. Scope and data source

This record covers detection precision, recall and mAP@0.5 for the three
candidate YOLO model sizes, plus inference FPS/latency. The only committed
annotation export is `cv_worker/annotations/video-sample/`. Its frame count and
resolution (647 frames, 768x432, 12 fps) match `cv_worker/videos/sample2.mp4`,
so that clip was used for inference. `cv_worker/videos/sample.mp4` is a
different 596-frame clip and must not be paired with these annotations.

`docs/week4_clip_manifest.csv` marks this clip as `demo_tuning`. The numbers
below are therefore tuning-clip evidence, **not** held-out evaluation results.
The held-out clips `video 2.mp4` and `video 3.mp4` remain
`planned_not_annotated`, and their source videos and CVAT access are not in
this checkout (`docs/week5_evaluation_annotation.md`).

## 2. Method

- Detector: `cvcore.detection.yolo.YOLODetector`, `cuda:0`, confidence `0.25`,
  classes `0` (person) and `2` (car).
- Ground truth: YOLO 1.1 per-frame exports under
  `cv_worker/annotations/video-sample/yolo/`. Annotation frame numbers are
  1-based; OpenCV frame `N` is read with `CAP_PROP_POS_FRAMES = N - 1`.
  Normalized boxes are converted to pixels with the clip resolution.
- Class mapping: the documented CVAT YOLO export uses `0 -> 0` (person) and
  `1 -> 2` (car), while the model uses car as class `2`. The evaluator applies
  `--class-map 0:0,1:2` by default; a label already numbered `2` passes through
  unchanged. The committed export uses `0` and `2` directly.
- Matching: per frame and class, predictions are sorted by confidence and
  greedily matched to unmatched ground-truth boxes at IoU >= 0.5 using
  `cv_worker.tracking_metrics.box_iou`. Unmatched predictions count as false
  positives; unmatched ground truth lowers recall.
- AP/mAP: all-point interpolated average precision per class; mAP@0.5 is the
  mean over classes present in the ground truth. Precision and recall are the
  aggregate IoU@0.5 values.
- Speed: 5 warm-up frames are excluded. Inference latency is measured around
  `YOLODetector.detect`; `avg_fps` is annotated frames divided by total
  inference wall time. Video decode, tracking and I/O are excluded, matching
  the convention in `docs/model_resolution_benchmark.md`.

## 3. Results

Raw rows: `docs/detection_evaluation.csv`.

| Model | Annotated frames | GT boxes | TP | FP | Precision | Recall | AP person | AP car | mAP@0.5 | Avg FPS | Mean latency | P95 latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `yolov8n.pt` | 257 | 330 | 212 | 67 | 0.7599 | 0.6424 | 0.6608 | 0.3934 | 0.5271 | 54.99 | 18.18 ms | 24.57 ms |
| `yolov8s.pt` | 257 | 330 | 217 | 77 | 0.7381 | 0.6576 | 0.7035 | 0.3862 | 0.5449 | 55.29 | 18.08 ms | 24.21 ms |
| `yolov8m.pt` | 257 | 330 | 238 | 89 | 0.7278 | 0.7212 | 0.6992 | 0.5598 | 0.6295 | 45.45 | 22.00 ms | 25.32 ms |

`yolov8m.pt` gives the best recall and mAP@0.5, mainly from car AP, but runs
below the `yolov8n.pt`/`yolov8s.pt` throughput. `yolov8n.pt` is the fastest at
about 55 FPS with the lowest mAP. These results come from one annotated tuning
clip and are not sufficient to select a production model; repeat on the
held-out clips once annotation is unblocked.

## 4. Second worker instance

The Redis supervisor already starts one worker process per camera ID
(`cv_worker/redis_worker_agent.py`). A second instance is started with a
different `camera_id`; the agent allocates the next free MJPEG port and writes
a separate `worker:running:<camera-id>` registry entry:

```powershell
$command = "worker:commands"
redis-cli publish $command '{"action":"start","camera_id":"cam-1","source":"cv_worker/videos/sample.mp4","options":{"max_frames":0}}'
redis-cli publish $command '{"action":"start","camera_id":"cam-2","source":"cv_worker/videos/sample2.mp4","options":{"max_frames":0}}'
redis-cli publish $command '{"action":"status"}'
redis-cli subscribe worker:status
```

`test_two_camera_instances_have_independent_registry_and_status` in
`cv_worker/test_redis_worker_agent.py` verifies that both workers are tracked
concurrently, receive different ports, and appear in the status message. Redis
is not running in this checkout, so this was verified with that unit test
rather than a live two-camera run. No production change was needed for the
second instance; the existing per-camera architecture already supports it.

## 5. Reproduce

From the repository root with the `cv_worker` virtual environment active:

```powershell
python -B -m cv_worker.detection_evaluation `
  --device cuda:0 `
  --models yolov8n.pt yolov8s.pt yolov8m.pt `
  --output docs/detection_evaluation.csv
```

The CLI defaults to `cv_worker/videos/sample2.mp4`, the `video-sample`
annotation directory and the `demo_tuning` clip role. Use `--video`,
`--annotations`, `--clip`, `--clip-role`, `--class-map` and `--iou-threshold`
when evaluating held-out clips. The script appends rows, so delete or rename
the CSV before a clean re-run.

## 6. Change log

| Date | Change |
|---|---|
| 2026-11-21 | Added detection precision/recall/mAP evaluation, FPS/latency recording, tuning-clip results, and two-worker regression coverage. |
