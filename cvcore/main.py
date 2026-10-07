"""
cvcore — AI Video Streaming Service

Provides a live MJPEG video stream with real-time YOLO object detection.
Designed to run headless in Docker (no cv2.imshow).

Usage:
  - Browser/frontend: <img src="http://localhost:8001/stream?source=0" />
  - Health check:      GET http://localhost:8001/health
"""

from __future__ import annotations

import asyncio
import os
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import cv2
import numpy as np
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from ultralytics import YOLO

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MODEL_PATH = os.getenv("MODEL_PATH", "weights/yolov8n.pt")
STREAM_FPS = int(os.getenv("STREAM_FPS", "15"))
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.5"))
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")

# ---------------------------------------------------------------------------
# Model Loading (singleton — loaded once at startup)
# ---------------------------------------------------------------------------
model: YOLO | None = None


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Load the YOLO model once on startup, release on shutdown."""
    global model
    print(f"[cvcore] Loading YOLO model from: {MODEL_PATH}")
    model = YOLO(MODEL_PATH)
    # Warm-up inference (primes CUDA kernels / JIT compilation)
    dummy = np.zeros((640, 640, 3), dtype=np.uint8)
    model.predict(dummy, verbose=False)
    print("[cvcore] Model loaded and warmed up.")
    yield
    model = None
    print("[cvcore] Shutdown complete.")


# ---------------------------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="CVCore — Video Streaming Service",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "cvcore",
        "model_loaded": model is not None,
    }


# ---------------------------------------------------------------------------
# Frame Generator (runs in a thread to avoid blocking the event loop)
# ---------------------------------------------------------------------------
def _generate_frames(source: str | int):
    """
    Synchronous generator that:
      1. Opens a video source (webcam index, file path, or RTSP URL)
      2. Runs YOLO detection on each frame
      3. Yields JPEG-encoded frames in MJPEG multipart format

    This function runs inside a dedicated thread via run_in_executor().
    """
    # Try to interpret source as an integer (webcam index)
    try:
        source = int(source)
    except (ValueError, TypeError):
        pass

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        # Yield a single error frame
        error_img = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(
            error_img,
            f"Cannot open: {source}",
            (30, 240),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 255),
            2,
        )
        _, buf = cv2.imencode(".jpg", error_img)
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n"
        )
        return

    frame_delay = 1.0 / STREAM_FPS

    try:
        while True:
            t0 = time.monotonic()
            ret, frame = cap.read()
            if not ret:
                # If it's a file, loop back to the beginning
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue

            # --- Run detection ---
            results = model.predict(
                frame,
                conf=CONFIDENCE_THRESHOLD,
                verbose=False,
            )

            # Draw bounding boxes on the frame
            annotated = results[0].plot()

            # Encode to JPEG
            _, buffer = cv2.imencode(
                ".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 80]
            )

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n"
                + buffer.tobytes()
                + b"\r\n"
            )

            # Throttle to target FPS
            elapsed = time.monotonic() - t0
            if elapsed < frame_delay:
                time.sleep(frame_delay - elapsed)

    finally:
        cap.release()


async def _async_frame_wrapper(source: str | int) -> AsyncGenerator[bytes, None]:
    """
    Wraps the synchronous frame generator so it plays nicely with
    FastAPI's async streaming without blocking the event loop.
    """
    loop = asyncio.get_event_loop()
    gen = _generate_frames(source)

    while True:
        try:
            frame = await loop.run_in_executor(None, next, gen)
            yield frame
        except StopIteration:
            break


# ---------------------------------------------------------------------------
# Streaming Endpoint
# ---------------------------------------------------------------------------
@app.get("/stream")
async def video_stream(
    source: str = Query(
        default="0",
        description=(
            "Video source: webcam index (0, 1, ...), "
            "file path (/app/videos/test.mp4), "
            "or RTSP URL (rtsp://...)"
        ),
    ),
):
    """
    Live MJPEG stream with real-time object detection.

    **Frontend usage:**
    ```html
    <img src="http://localhost:8001/stream?source=0" />
    ```

    The stream uses ``multipart/x-mixed-replace`` — the browser
    continuously replaces the image content, creating a live video feed.
    """
    return StreamingResponse(
        _async_frame_wrapper(source),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )
