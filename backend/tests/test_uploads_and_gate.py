import io
import cv2
import numpy as np
import pytest

from app.core.gate_driver import GateDriverError, HttpRelayGateDriver, SimulatedGateDriver, build_gate_driver
from app.core.ingestion import pipeline


# ---------------------------------------------------------------- uploads
def test_video_upload_rejects_bad_extension(client):
    res = client.post("/api/stream/upload", files={"file": ("evil.exe", b"MZ...", "application/octet-stream")})
    assert res.status_code == 400


def test_video_upload_rejects_non_video_content(client):
    from app.routers.stream import _start_request_timestamps
    _start_request_timestamps.clear()
    res = client.post("/api/stream/upload", files={"file": ("clip.mp4", b"not a video at all", "video/mp4")})
    assert res.status_code == 400


def test_video_upload_ignores_client_path(client, tmp_path, monkeypatch):
    """A traversal filename must never decide where the file is written."""
    from app.routers import stream
    stream._start_request_timestamps.clear()
    monkeypatch.setattr(stream, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(stream.pipeline, "start", lambda *a, **k: None)

    # Build a tiny real video
    vid = tmp_path / "src.mp4"
    w = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"mp4v"), 5, (64, 48))
    for _ in range(5):
        w.write(np.full((48, 64, 3), 128, np.uint8))
    w.release()
    payload = vid.read_bytes()
    vid.unlink()

    res = client.post("/api/stream/upload", files={"file": ("../../../escaped.mp4", payload, "video/mp4")})
    assert res.status_code == 200, res.text
    saved = list(tmp_path.glob("video_*.mp4"))
    assert len(saved) == 1
    assert not (tmp_path.parent / "escaped.mp4").exists()


def test_video_upload_size_limit(client, tmp_path, monkeypatch):
    from app.routers import stream
    stream._start_request_timestamps.clear()
    monkeypatch.setattr(stream, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(stream, "MAX_VIDEO_UPLOAD_MB", 1)
    res = client.post("/api/stream/upload", files={"file": ("big.mp4", b"0" * (1024 * 1024 + 10), "video/mp4")})
    assert res.status_code == 413
    assert list(tmp_path.iterdir()) == []


def test_stream_start_rejects_arbitrary_file_paths(client):
    from app.routers.stream import _start_request_timestamps
    _start_request_timestamps.clear()
    res = client.post("/api/stream/start", json={"source_type": "file", "source_uri": "/etc/passwd"})
    assert res.status_code == 400
    res = client.post("/api/stream/start", json={"source_type": "webcam", "source_uri": "http://example.com/x"})
    assert res.status_code == 400
    res = client.post("/api/stream/start", json={"source_type": "ftp", "source_uri": ""})
    assert res.status_code == 400


def test_inspect_rejects_path_outside_samples(client):
    res = client.post("/api/inspect/image", data={"image_path": "../app/config.py"})
    assert res.status_code == 404
    res = client.post("/api/inspect/image", data={"image_path": "/static/samples/../snapshots/x.jpg"})
    assert res.status_code == 404


def test_inspect_rejects_bad_image_extension(client):
    res = client.post("/api/inspect/image", files={"file": ("x.svg", b"<svg/>", "image/svg+xml")})
    assert res.status_code == 400


# ---------------------------------------------------------------- gate driver
class _FailingDriver(SimulatedGateDriver):
    def open(self, duration_sec, reason=""):
        raise GateDriverError("relay offline")

    def close(self, reason=""):
        raise GateDriverError("relay offline")


def test_default_driver_is_simulated():
    assert isinstance(build_gate_driver("simulated"), SimulatedGateDriver)
    assert isinstance(build_gate_driver("nonsense"), SimulatedGateDriver)


def test_http_relay_requires_url():
    with pytest.raises(ValueError):
        HttpRelayGateDriver(open_url="")


def test_failed_open_keeps_gate_closed(monkeypatch):
    pipeline.close_gate_barrier()
    monkeypatch.setattr(pipeline, "gate_driver", _FailingDriver())
    assert pipeline.trigger_gate_barrier(duration_sec=2) is False
    assert pipeline.get_gate_state()["status"] == "CLOSED"
    assert "relay offline" in pipeline.last_gate_error


def test_toggle_reports_hardware_failure(client, monkeypatch):
    pipeline.gate_driver.close()
    with pipeline._gate_lock:
        pipeline.gate_status = "CLOSED"
    monkeypatch.setattr(pipeline, "gate_driver", _FailingDriver())
    res = client.post("/api/stream/gate/toggle")
    assert res.status_code == 502


def test_gate_auto_closes_after_duration():
    import time
    assert pipeline.trigger_gate_barrier(duration_sec=0.2)
    assert pipeline.get_gate_state()["status"] == "OPEN"
    time.sleep(0.6)
    assert pipeline.get_gate_state()["status"] == "CLOSED"


def test_http_relay_driver_sends_request(monkeypatch):
    calls = []

    class _Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(req, timeout):
        calls.append((req.full_url, req.get_method()))
        return _Resp()

    monkeypatch.setattr("app.core.gate_driver.urllib.request.urlopen", fake_urlopen)
    d = HttpRelayGateDriver(open_url="http://relay.local/on", close_url="http://relay.local/off", method="POST")
    d.open(5)
    d.close()
    assert calls == [("http://relay.local/on", "POST"), ("http://relay.local/off", "POST")]
