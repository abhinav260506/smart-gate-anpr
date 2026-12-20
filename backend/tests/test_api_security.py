import pytest
from app.config import CORS_ALLOWED_ORIGINS

def test_cors_headers_restrictive(client):
    # Origin allowed
    origin = CORS_ALLOWED_ORIGINS[0] if CORS_ALLOWED_ORIGINS else "http://localhost:5173"
    res = client.get("/", headers={"Origin": origin})
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == origin

    # Disallowed origin should not be granted access-control-allow-origin
    bad_res = client.get("/", headers={"Origin": "http://malicious-site.com"})
    assert bad_res.headers.get("access-control-allow-origin") != "http://malicious-site.com"

def test_rate_limiting_stream_start(client, monkeypatch):
    from app.routers.stream import _start_request_timestamps
    _start_request_timestamps.clear()

    # Fast mock of pipeline.start so video rendering doesn't slow down tests
    monkeypatch.setattr("app.routers.stream.pipeline.start", lambda *a, **kw: None)

    # Rapid successive start calls
    responses = []
    for _ in range(7):
        r = client.post("/api/stream/start", json={"source_type": "demo", "source_uri": ""})
        responses.append(r.status_code)

    # 429 Too Many Requests must trigger when limit exceeded
    assert 429 in responses
