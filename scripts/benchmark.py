#!/usr/bin/env python3
"""
Repeatable benchmark for the cvcore detection + tracking pipeline.

Measures per-frame inference latency, FPS, CPU %, RAM, and (when available)
GPU utilization + VRAM.  Results are written to a CSV so you can compare
model variants (yolov8n vs yolov8s vs yolov8m, CPU vs CUDA, etc.).

Runs from the repo root:

    python scripts/benchmark.py                              # defaults
    python scripts/benchmark.py --model yolov8s.pt --device cuda:0
    python scripts/benchmark.py --video samples/traffic.mp4 --frames 500

Inside Docker (cvcore container):

    docker compose exec cvcore python /app/scripts/benchmark.py \
        --model weights/yolov8n.pt --device cpu --frames 300

Dependencies (add to your venv / Dockerfile):

    pip install psutil pynvml
"""

from __future__ import annotations

import argparse
import csv
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import psutil

# ---------------------------------------------------------------------------
# Resolve imports: script lives in <repo>/scripts/, packages in <repo>/
# ---------------------------------------------------------------------------
_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from cvcore.detection.yolo import YOLODetector          # noqa: E402
from cvcore.tracking.bytetrack import ByteTracker        # noqa: E402

# ---------------------------------------------------------------------------
# Optional GPU monitoring via pynvml
# ---------------------------------------------------------------------------
_HAS_NVML = False
try:
    import pynvml

    pynvml.nvmlInit()
    _HAS_NVML = True
except Exception:
    pynvml = None  # type: ignore[assignment]


def _gpu_stats(device_index: int = 0) -> dict[str, float]:
    """Return GPU utilization (%) and VRAM usage (MB) via NVML, or zeros."""
    if not _HAS_NVML:
        return {"gpu_util_pct": 0.0, "vram_used_mb": 0.0, "vram_total_mb": 0.0}
    try:
        handle = pynvml.nvmlDeviceGetHandleByIndex(device_index)
        util = pynvml.nvmlDeviceGetUtilizationRates(handle)
        mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
        return {
            "gpu_util_pct": float(util.gpu),
            "vram_used_mb": mem.used / (1024 ** 2),
            "vram_total_mb": mem.total / (1024 ** 2),
        }
    except Exception:
        return {"gpu_util_pct": 0.0, "vram_used_mb": 0.0, "vram_total_mb": 0.0}


# ---------------------------------------------------------------------------
# Synthetic frame generator (no video file needed)
# ---------------------------------------------------------------------------
def _synthetic_frames(
    width: int, height: int, count: int
) -> list[np.ndarray]:
    """Generate random BGR uint8 frames for deterministic benchmarking."""
    rng = np.random.default_rng(seed=42)
    return [
        rng.integers(0, 256, (height, width, 3), dtype=np.uint8)
        for _ in range(count)
    ]


# ---------------------------------------------------------------------------
# Warm-up
# ---------------------------------------------------------------------------
def _warmup(detector: YOLODetector, n: int = 5) -> None:
    """Run a few throwaway inferences so CUDA kernels / JIT are primed."""
    dummy = np.zeros((640, 640, 3), dtype=np.uint8)
    for _ in range(n):
        detector.detect(dummy, camera_id="warmup")


# ---------------------------------------------------------------------------
# Core benchmark loop
# ---------------------------------------------------------------------------
def run_benchmark(
    *,
    model_path: str,
    device: str,
    confidence: float,
    video_path: str | None,
    num_frames: int,
    img_width: int,
    img_height: int,
    warmup_frames: int,
    include_tracking: bool,
    gpu_index: int,
) -> dict:
    """Execute the benchmark and return an aggregate result dict."""

    # ---- Build pipeline components ----
    detector = YOLODetector(
        model=model_path,
        confidence=confidence,
        device=device,
    )
    tracker = ByteTracker() if include_tracking else None

    # ---- Prepare frames ----
    if video_path and Path(video_path).is_file():
        cap = cv2.VideoCapture(video_path)
        frames: list[np.ndarray] = []
        while len(frames) < num_frames:
            ok, frame = cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  # loop
                ok, frame = cap.read()
                if not ok:
                    break
            frames.append(frame)
        cap.release()
        if not frames:
            print(f"[ERROR] Could not read frames from {video_path}", file=sys.stderr)
            sys.exit(1)
        source_label = Path(video_path).name
        actual_h, actual_w = frames[0].shape[:2]
    else:
        frames = _synthetic_frames(img_width, img_height, num_frames)
        source_label = f"synthetic_{img_width}x{img_height}"
        actual_w, actual_h = img_width, img_height

    num_frames = len(frames)  # clamp if video was shorter
    print(f"[bench] {num_frames} frames ready  ({actual_w}x{actual_h})  source={source_label}")

    # ---- Warm-up ----
    print(f"[bench] Warming up ({warmup_frames} frames) …")
    _warmup(detector, n=warmup_frames)

    # ---- Snapshot baseline resource usage ----
    process = psutil.Process(os.getpid())
    cpu_readings: list[float] = []
    ram_readings: list[float] = []
    gpu_util_readings: list[float] = []
    vram_readings: list[float] = []
    latencies: list[float] = []

    # Pre-call to prime psutil's per-process CPU counter
    process.cpu_percent()
    time.sleep(0.1)

    # ---- Benchmark loop ----
    print(f"[bench] Running {num_frames} frames  model={model_path}  device={device} …")
    wall_start = time.perf_counter()

    for i, frame in enumerate(frames):
        t0 = time.perf_counter()

        # --- Detection ---
        detections = detector.detect(frame, camera_id="bench")

        # --- Tracking (optional) ---
        if tracker is not None:
            tracker.update(detections, camera_id="bench")

        t1 = time.perf_counter()

        latency_ms = (t1 - t0) * 1_000.0
        latencies.append(latency_ms)

        # --- System metrics (sampled every frame) ---
        cpu_readings.append(process.cpu_percent())
        ram_readings.append(process.memory_info().rss / (1024 ** 2))  # MB

        gpu = _gpu_stats(gpu_index)
        gpu_util_readings.append(gpu["gpu_util_pct"])
        vram_readings.append(gpu["vram_used_mb"])

        # Progress every 10 %
        if (i + 1) % max(1, num_frames // 10) == 0:
            pct = 100.0 * (i + 1) / num_frames
            print(f"  [{pct:5.1f}%]  frame {i+1}/{num_frames}  latency={latency_ms:.1f} ms")

    wall_end = time.perf_counter()
    wall_total = wall_end - wall_start
    avg_fps = num_frames / wall_total if wall_total > 0 else 0.0

    # ---- Aggregate stats ----
    result = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "model": Path(model_path).name,
        "device": device,
        "confidence": confidence,
        "source": source_label,
        "resolution": f"{actual_w}x{actual_h}",
        "num_frames": num_frames,
        "include_tracking": include_tracking,
        "wall_time_s": round(wall_total, 3),
        "avg_fps": round(avg_fps, 2),
        "latency_mean_ms": round(statistics.mean(latencies), 2),
        "latency_median_ms": round(statistics.median(latencies), 2),
        "latency_p95_ms": round(sorted(latencies)[int(len(latencies) * 0.95)], 2),
        "latency_p99_ms": round(sorted(latencies)[int(len(latencies) * 0.99)], 2),
        "latency_min_ms": round(min(latencies), 2),
        "latency_max_ms": round(max(latencies), 2),
        "latency_stdev_ms": round(statistics.stdev(latencies), 2) if len(latencies) > 1 else 0.0,
        "cpu_mean_pct": round(statistics.mean(cpu_readings), 2),
        "cpu_max_pct": round(max(cpu_readings), 2),
        "ram_mean_mb": round(statistics.mean(ram_readings), 1),
        "ram_peak_mb": round(max(ram_readings), 1),
        "gpu_util_mean_pct": round(statistics.mean(gpu_util_readings), 2),
        "gpu_util_max_pct": round(max(gpu_util_readings), 2),
        "vram_mean_mb": round(statistics.mean(vram_readings), 1),
        "vram_peak_mb": round(max(vram_readings), 1),
        "python_version": platform.python_version(),
        "os": platform.system(),
    }
    return result


# ---------------------------------------------------------------------------
# Pretty-print and CSV output
# ---------------------------------------------------------------------------
_CSV_COLUMNS = [
    "timestamp", "model", "device", "confidence", "source", "resolution",
    "num_frames", "include_tracking", "wall_time_s", "avg_fps",
    "latency_mean_ms", "latency_median_ms", "latency_p95_ms", "latency_p99_ms",
    "latency_min_ms", "latency_max_ms", "latency_stdev_ms",
    "cpu_mean_pct", "cpu_max_pct", "ram_mean_mb", "ram_peak_mb",
    "gpu_util_mean_pct", "gpu_util_max_pct", "vram_mean_mb", "vram_peak_mb",
    "python_version", "os",
]


def _print_summary(result: dict) -> None:
    print("\n" + "=" * 64)
    print("  BENCHMARK RESULTS")
    print("=" * 64)
    print(f"  Model           : {result['model']}")
    print(f"  Device          : {result['device']}")
    print(f"  Source          : {result['source']}  ({result['resolution']})")
    print(f"  Frames          : {result['num_frames']}")
    print(f"  Tracking        : {'yes' if result['include_tracking'] else 'no'}")
    print("-" * 64)
    print(f"  Wall time       : {result['wall_time_s']:.2f} s")
    print(f"  Avg FPS         : {result['avg_fps']:.2f}")
    print(f"  Latency  mean   : {result['latency_mean_ms']:.2f} ms")
    print(f"  Latency  median : {result['latency_median_ms']:.2f} ms")
    print(f"  Latency  P95    : {result['latency_p95_ms']:.2f} ms")
    print(f"  Latency  P99    : {result['latency_p99_ms']:.2f} ms")
    print(f"  Latency  stdev  : {result['latency_stdev_ms']:.2f} ms")
    print("-" * 64)
    print(f"  CPU  mean / max : {result['cpu_mean_pct']:.1f}%  /  {result['cpu_max_pct']:.1f}%")
    print(f"  RAM  mean / peak: {result['ram_mean_mb']:.0f} MB  /  {result['ram_peak_mb']:.0f} MB")
    if result["gpu_util_mean_pct"] > 0 or result["vram_mean_mb"] > 0:
        print(f"  GPU  mean / max : {result['gpu_util_mean_pct']:.1f}%  /  {result['gpu_util_max_pct']:.1f}%")
        print(f"  VRAM mean / peak: {result['vram_mean_mb']:.0f} MB  /  {result['vram_peak_mb']:.0f} MB")
    else:
        print("  GPU             : not detected (install pynvml + NVIDIA driver)")
    print("=" * 64)


def _write_csv(result: dict, csv_path: Path) -> None:
    file_exists = csv_path.is_file()
    with open(csv_path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=_CSV_COLUMNS, extrasaction="ignore")
        if not file_exists:
            writer.writeheader()
        writer.writerow(result)
    print(f"\n[bench] Results appended to {csv_path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark cvcore detection + tracking pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:

  # Quick CPU test with synthetic frames
  python scripts/benchmark.py --model yolov8n.pt --device cpu --frames 100

  # Compare model sizes on GPU
  python scripts/benchmark.py --model yolov8n.pt --device cuda:0 --frames 500
  python scripts/benchmark.py --model yolov8s.pt --device cuda:0 --frames 500
  python scripts/benchmark.py --model yolov8m.pt --device cuda:0 --frames 500

  # Benchmark with a real video
  python scripts/benchmark.py --video samples/traffic.mp4 --frames 300

  # Detection only (no tracking overhead)
  python scripts/benchmark.py --model yolov8n.pt --no-tracking
        """,
    )
    parser.add_argument(
        "--model", default="yolov8n.pt",
        help="Path or name of the YOLO weights file (default: yolov8n.pt).",
    )
    parser.add_argument(
        "--device", default="cpu",
        help="Inference device: 'cpu', 'cuda:0', '0', etc. (default: cpu).",
    )
    parser.add_argument(
        "--confidence", type=float, default=0.25,
        help="Detection confidence threshold (default: 0.25).",
    )
    parser.add_argument(
        "--video", default=None,
        help="Path to a video file.  If omitted, synthetic frames are used.",
    )
    parser.add_argument(
        "--frames", type=int, default=200,
        help="Number of frames to benchmark (default: 200).",
    )
    parser.add_argument(
        "--width", type=int, default=1280,
        help="Width of synthetic frames (default: 1280).",
    )
    parser.add_argument(
        "--height", type=int, default=720,
        help="Height of synthetic frames (default: 720).",
    )
    parser.add_argument(
        "--warmup", type=int, default=10,
        help="Number of warm-up frames before timing starts (default: 10).",
    )
    parser.add_argument(
        "--no-tracking", action="store_true",
        help="Benchmark detection only, skip ByteTracker.",
    )
    parser.add_argument(
        "--gpu-index", type=int, default=0,
        help="NVML GPU device index for monitoring (default: 0).",
    )
    parser.add_argument(
        "--output", default="benchmark_results.csv",
        help="CSV file to append results to (default: benchmark_results.csv).",
    )
    args = parser.parse_args()

    result = run_benchmark(
        model_path=args.model,
        device=args.device,
        confidence=args.confidence,
        video_path=args.video,
        num_frames=args.frames,
        img_width=args.width,
        img_height=args.height,
        warmup_frames=args.warmup,
        include_tracking=not args.no_tracking,
        gpu_index=args.gpu_index,
    )

    _print_summary(result)

    csv_path = Path(args.output)
    _write_csv(result, csv_path)


if __name__ == "__main__":
    main()
