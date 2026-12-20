import threading
import time

from app.core.ingestion import VideoIngestionPipeline


def _slow_loop(self, stop_event=None):
    # Stand-in for a video run: keeps going until told to stop
    while not stop_event.is_set():
        time.sleep(0.01)


def test_starting_while_running_does_not_deadlock(monkeypatch):
    """Starting a new video while one is playing used to freeze the whole server."""
    monkeypatch.setattr(VideoIngestionPipeline, "_processing_loop", _slow_loop)
    p = VideoIngestionPipeline()

    def start_twice():
        p.start(source_type="file", source_uri="a.mp4")
        p.start(source_type="file", source_uri="b.mp4")

    t = threading.Thread(target=start_twice, daemon=True)
    t.start()
    t.join(timeout=5)
    assert not t.is_alive(), "pipeline.start() deadlocked when a run was already active"

    first_thread_count = threading.active_count()
    p.stop()
    assert p.is_running is False
    assert threading.active_count() <= first_thread_count
