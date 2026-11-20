"""Serve the worker's latest annotated frame as a local MJPEG stream."""


import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Condition, Event, Thread
from typing import Self
from urllib.parse import urlsplit

import cv2
import numpy as np

_VIEWER_HTML = b"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Camera preview</title>
  <style>
    body { margin: 0; padding: 24px; background: #111827; color: #f3f4f6;
           font-family: system-ui, sans-serif; }
    main { max-width: 1200px; margin: auto; }
    h1 { font-size: 24px; margin-bottom: 6px; }
    p { color: #cbd5e1; }
    img { display: block; width: 100%; height: auto; background: #030712;
          border: 1px solid #374151; border-radius: 8px; }
  </style>
</head>
<body>
  <main>
    <h1>Camera preview</h1>
    <p id="status" role="status">Waiting for video...</p>
    <img src="/stream.mjpg" alt="Annotated camera video">
  </main>
  <script>
    async function updateStatus() {
      const label = document.getElementById('status');
      try {
        const response = await fetch('/health', {cache: 'no-store'});
        const state = await response.json();
        label.textContent = state.finished
          ? 'Video finished. Showing the last frame.'
          : (state.frame_id ? 'Playing - frame ' + state.frame_id
                            : 'Waiting for video...');
      } catch {
        label.textContent = 'Worker stopped. Start it again to watch the video.';
      }
    }
    updateStatus();
    setInterval(updateStatus, 1000);
  </script>
</body>
</html>
"""


class MJPEGServer:
    """Keep one JPEG in memory and share it with connected viewers.

    Use as a context manager. Browser connections run in separate threads;
    slow viewers can skip frames without building an unbounded frame queue.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8001,
        jpeg_quality: int = 85,
    ) -> None:
        if not 0 <= jpeg_quality <= 100:
            raise ValueError("JPEG quality must be between 0 and 100.")

        self._quality = jpeg_quality
        self._condition = Condition()
        self._viewer_connected = Event()
        self._jpeg: bytes | None = None
        self._sequence = 0
        self._frame_id = 0
        self._finished = False
        self._closed = False

        self._httpd = ThreadingHTTPServer(
            (host, port), self._make_handler()
        )
        self._httpd.daemon_threads = True

        self._thread = Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.1},
            name="mjpeg-http",
            daemon=True,
        )

        browser_host = "127.0.0.1" if host == "0.0.0.0" else host
        self.url = f"http://{browser_host}:{self._httpd.server_port}"

    def __enter__(self) -> "Self":
        try:
            self._thread.start()
        except BaseException:
            self._httpd.server_close()
            raise
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def publish(self, frame: np.ndarray, *, frame_id: int) -> None:
        """Encode an annotated BGR frame once, then notify every viewer."""
        success, encoded = cv2.imencode(
            ".jpg",
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, self._quality],
        )
        if not success:
            raise RuntimeError(
                "Could not encode the annotated frame as JPEG."
            )

        with self._condition:
            if self._closed or self._finished:
                raise RuntimeError(
                    "Cannot publish to a finished or closed stream."
                )

            self._jpeg = encoded.tobytes()
            self._frame_id = frame_id
            self._sequence += 1
            self._condition.notify_all()

    def wait_for_viewer(self, timeout: float = 10.0) -> bool:
        """Give the browser time to connect before playback starts."""
        return self._viewer_connected.wait(timeout)

    def finish(self) -> None:
        """End playback but retain the last JPEG."""
        with self._condition:
            self._finished = True
            self._condition.notify_all()

    def close(self) -> None:
        """Stop the HTTP server and release the port."""
        with self._condition:
            if self._closed:
                return

            self._closed = True
            self._condition.notify_all()

        if self._thread.is_alive():
            self._httpd.shutdown()
            self._thread.join(timeout=2.0)

        self._httpd.server_close()

    def _next_frame(self, previous_sequence: int):
        with self._condition:
            if self._closed:
                return None

            if self._finished:
                # Playback has ended. A viewer that has not seen the retained
                # frame yet still gets it once; viewers that already have it
                # close cleanly instead of looping on the same JPEG.
                if self._jpeg is None:
                    return None
                if previous_sequence < 0 or self._sequence > previous_sequence:
                    return self._sequence, self._frame_id, self._jpeg
                return None

            self._condition.wait_for(
                lambda: self._closed
                or self._finished
                or (
                    self._jpeg is not None
                    and self._sequence > previous_sequence
                )
            )

            if self._closed or self._jpeg is None:
                return None

            if self._sequence <= previous_sequence:
                return None

            return self._sequence, self._frame_id, self._jpeg

    def _make_handler(self):
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                # Keep the terminal focused on worker output.
                pass

            def _send_body(
                self, body: bytes, content_type: str
            ) -> None:
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                self.connection.settimeout(2.0)
                path = urlsplit(self.path).path

                try:
                    if path == "/":
                        self._send_body(
                            _VIEWER_HTML,
                            "text/html; charset=utf-8",
                        )

                    elif path == "/health":
                        with owner._condition:
                            state = {
                                "status": "ok",
                                "frame_id": owner._frame_id,
                                "finished": owner._finished,
                            }

                        self._send_body(
                            json.dumps(state).encode(),
                            "application/json",
                        )

                    elif path == "/stream.mjpg":
                        self._send_stream()

                    else:
                        self.send_error(404, "Not found")

                except OSError:
                    # A disconnected browser ends only this connection.
                    return

            def _send_stream(self) -> None:
                self.send_response(200)
                self.send_header(
                    "Content-Type",
                    "multipart/x-mixed-replace; boundary=frame",
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()

                owner._viewer_connected.set()
                sequence = -1

                while True:
                    item = owner._next_frame(sequence)

                    if item is None:
                        self.wfile.write(b"--frame--\r\n")
                        return

                    sequence, frame_id, jpeg = item

                    headers = (
                        "--frame\r\n"
                        "Content-Type: image/jpeg\r\n"
                        f"Content-Length: {len(jpeg)}\r\n"
                        f"X-Frame-Id: {frame_id}\r\n\r\n"
                    ).encode("ascii")

                    self.wfile.write(headers + jpeg + b"\r\n")
                    self.wfile.flush()

        return Handler