import pytest
from fastapi import HTTPException
from app.routers.stream import validate_rtsp_url

def test_invalid_scheme():
    with pytest.raises(HTTPException) as exc:
        validate_rtsp_url("http://example.com/stream", allow_local=False)
    assert exc.value.status_code == 400
    assert "Invalid RTSP scheme" in exc.value.detail

def test_empty_uri():
    with pytest.raises(HTTPException) as exc:
        validate_rtsp_url("", allow_local=False)
    assert exc.value.status_code == 400

def test_private_ip_blocked_by_default():
    for private_uri in [
        "rtsp://192.168.1.50/ch0",
        "rtsp://10.0.0.12/live",
        "rtsp://172.16.5.2/stream",
        "rtsp://127.0.0.1:554/cam",
        "rtsp://localhost:554/live"
    ]:
        with pytest.raises(HTTPException) as exc:
            validate_rtsp_url(private_uri, allow_local=False)
        assert exc.value.status_code == 400

def test_private_ip_allowed_when_flag_set():
    # When allow_local is True, should not raise
    validate_rtsp_url("rtsp://192.168.1.50/ch0", allow_local=True)
