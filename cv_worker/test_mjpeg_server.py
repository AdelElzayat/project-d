import threading
import urllib.request

import numpy as np
import pytest

from cv_worker.mjpeg_server import MJPEGServer


@pytest.fixture
def stream():
    server = MJPEGServer(host="127.0.0.1", port=0)
    server.__enter__()
    yield server
    server.close()


def frame():
    return np.full((2, 2, 3), 42, dtype=np.uint8)


def test_viewer_connecting_after_finish_gets_the_last_frame_once(stream):
    stream.publish(frame(), frame_id=7)
    stream.finish()

    for _ in range(2):
        with urllib.request.urlopen(
            f"{stream.url}/stream.mjpg", timeout=3
        ) as response:
            body = response.read()

        assert body.count(b"--frame\r\n") == 1
        assert b"X-Frame-Id: 7\r\n" in body
        assert body.endswith(b"--frame--\r\n")


def test_existing_viewer_keeps_the_unseen_last_frame_after_finish(stream):
    stream.publish(frame(), frame_id=8)
    assert stream._next_frame(-1) is not None
    stream.publish(frame(), frame_id=9)
    stream.finish()

    sequence, frame_id, jpeg = stream._next_frame(1)
    assert (sequence, frame_id) == (2, 9)
    assert jpeg

    assert stream._next_frame(sequence) is None


def test_viewer_connected_during_playback_is_not_broken_by_finish(stream):
    bodies = []

    def watch():
        with urllib.request.urlopen(
            f"{stream.url}/stream.mjpg", timeout=3
        ) as response:
            bodies.append(response.read())

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    assert stream.wait_for_viewer(timeout=3)

    stream.publish(frame(), frame_id=3)
    stream.finish()
    thread.join(timeout=3)

    assert not thread.is_alive()
    assert b"X-Frame-Id: 3\r\n" in bodies[0]
    assert bodies[0].endswith(b"--frame--\r\n")
