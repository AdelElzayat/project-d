# Detection pipeline benchmark: model size and input resolution

Measured with `scripts/benchmark.py` on the full `cvcore` detection + ByteTracker
pipeline. One run per model/resolution pair; raw rows are in
`docs/benchmark_results.csv`.

## Setup

| Item | Value |
|---|---|
| Script | `scripts/benchmark.py` |
| Device | `cuda:0` |
| Models | `yolov8n.pt`, `yolov8s.pt`, `yolov8m.pt` |
| Input | Synthetic BGR frames (seed 42), 640x360, 1280x720, 1920x1080 |
| Frames | 200 measured, 10 warm-up |
| Tracking | Enabled (ByteTracker) |
| Confidence | 0.25 |
| Detection `imgsz` | 640 (fixed in `YOLODetector`) |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU, CUDA 13.0 |
| Software | Python 3.13.15, Windows 11, torch 2.14.1+cu130, ultralytics 8.4.174, opencv-python 5.0.0, numpy 2.5.3, psutil 7.2.2 |

Reproduction command, repeated for each model and resolution pair:

```powershell
.\cv_worker\.venv\Scripts\python.exe scripts/benchmark.py `
  --model yolov8n.pt --device cuda:0 `
  --width 640 --height 360 --frames 200 --warmup 10 `
  --output docs/benchmark_results.csv
```

## Throughput and latency

| Model | Input resolution | Avg FPS | Mean (ms) | Median (ms) | P95 (ms) | P99 (ms) |
|---|---|---:|---:|---:|---:|---:|
| yolov8n.pt | 640x360 | 61.82 | 15.93 | 14.95 | 20.98 | 28.25 |
| yolov8n.pt | 1280x720 | 60.17 | 16.35 | 15.98 | 21.34 | 24.19 |
| yolov8n.pt | 1920x1080 | 45.78 | 21.56 | 17.74 | 34.92 | 63.77 |
| yolov8s.pt | 640x360 | 31.57 | 31.32 | 31.27 | 37.65 | 45.53 |
| yolov8s.pt | 1280x720 | 28.50 | 34.71 | 32.76 | 49.32 | 60.75 |
| yolov8s.pt | 1920x1080 | 32.15 | 30.74 | 30.81 | 35.48 | 39.09 |
| yolov8m.pt | 640x360 | 27.20 | 36.41 | 35.95 | 44.89 | 75.63 |
| yolov8m.pt | 1280x720 | 25.35 | 39.07 | 38.88 | 44.41 | 54.87 |
| yolov8m.pt | 1920x1080 | 26.88 | 36.81 | 36.75 | 42.41 | 61.31 |

## Resource usage

| Model | Input resolution | CPU mean (%) | RAM peak (MB) | GPU util mean (%) | VRAM peak (MB) |
|---|---|---:|---:|---:|---:|
| yolov8n.pt | 640x360 | 93.95 | 1461.9 | 18.15 | 390.6 |
| yolov8n.pt | 1280x720 | 92.52 | 1858.2 | 17.89 | 390.6 |
| yolov8n.pt | 1920x1080 | 94.97 | 2517.9 | 13.94 | 390.6 |
| yolov8s.pt | 640x360 | 95.37 | 1487.2 | 24.73 | 454.6 |
| yolov8s.pt | 1280x720 | 94.71 | 1884.5 | 29.12 | 454.6 |
| yolov8s.pt | 1920x1080 | 90.77 | 2538.5 | 24.67 | 454.6 |
| yolov8m.pt | 640x360 | 94.61 | 1543.4 | 39.43 | 540.6 |
| yolov8m.pt | 1280x720 | 94.59 | 1940.9 | 38.78 | 540.6 |
| yolov8m.pt | 1920x1080 | 94.06 | 2599.4 | 41.26 | 540.6 |

## Notes

- `yolov8n.pt` is the only candidate above 30 FPS at every resolution; it holds
  about 60 FPS through 720p and drops to 45.78 FPS at 1080p. `yolov8s.pt` and
  `yolov8m.pt` stay in the 25-32 FPS range.
- Peak RAM tracks the synthetic frame buffer (roughly 1.5 / 1.9 / 2.5 GB for
  360p / 720p / 1080p); peak VRAM tracks the model size (391 / 455 / 541 MB).
- `YOLODetector` resizes every frame to `imgsz=640`, so changing the source
  resolution changes preprocessing cost and memory use, not the inference
  resolution. These are single-run pipeline measurements on synthetic frames;
  they exclude video decode and do not measure detection accuracy.
