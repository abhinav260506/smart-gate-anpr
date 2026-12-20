import pytest
from app.core.security import (
    SESSION_COOKIE,
    create_session_token,
    decode_session_token,
    hash_password,
    login_throttle,
    verify_password,
)
from app.database.models import User


@pytest.fixture
def operator(db_session):
    user = User(username="guard1", password_hash=hash_password("correct-horse-1"), role="guard")
    db_session.add(user)
    db_session.commit()
    login_throttle._failures.clear()
    return user


def test_password_hashing_roundtrip():
    h = hash_password("s3cret-pass")
    assert h.startswith("pbkdf2_sha256$")
    assert verify_password("s3cret-pass", h)
    assert not verify_password("wrong", h)
    assert not verify_password("s3cret-pass", "garbage")


def test_token_roundtrip_and_tamper():
    tok = create_session_token("alice", "admin")
    assert decode_session_token(tok)["sub"] == "alice"
    body, sig = tok.split(".")
    assert decode_session_token(body + "." + sig[:-2] + "xx") is None
    assert decode_session_token(create_session_token("bob", "guard", ttl_hours=-1)) is None


@pytest.mark.parametrize("method,path", [
    ("get", "/api/vehicles"),
    ("get", "/api/events"),
    ("get", "/api/stats"),
    ("post", "/api/stream/gate/toggle"),
    ("post", "/api/stream/start"),
    ("get", "/api/stream/video_feed"),
    ("get", "/static/snapshots/anything.jpg"),
    ("get", "/api/visitors"),
])
def test_api_requires_login(anon_client, method, path):
    res = getattr(anon_client, method)(path)
    assert res.status_code == 401


def test_public_endpoints_stay_open(anon_client):
    assert anon_client.get("/").status_code == 200


def test_login_success_sets_cookie_and_allows_access(anon_client, operator):
    res = anon_client.post("/api/auth/login", json={"username": "guard1", "password": "correct-horse-1"})
    assert res.status_code == 200
    assert SESSION_COOKIE in res.cookies
    assert anon_client.get("/api/auth/me").json()["username"] == "guard1"
    assert anon_client.get("/api/vehicles").status_code == 200


def test_login_wrong_password(anon_client, operator):
    res = anon_client.post("/api/auth/login", json={"username": "guard1", "password": "nope"})
    assert res.status_code == 401


def test_login_lockout_after_repeated_failures(anon_client, operator):
    for _ in range(5):
        anon_client.post("/api/auth/login", json={"username": "guard1", "password": "nope"})
    res = anon_client.post("/api/auth/login", json={"username": "guard1", "password": "correct-horse-1"})
    assert res.status_code == 429


def test_cookie_session_needs_csrf_header_for_writes(anon_client, operator, monkeypatch):
    monkeypatch.setattr("app.routers.stream.pipeline.trigger_gate_barrier", lambda *a, **k: True)
    anon_client.post("/api/auth/login", json={"username": "guard1", "password": "correct-horse-1"})
    assert anon_client.post("/api/stream/gate/toggle").status_code == 403
    ok = anon_client.post("/api/stream/gate/toggle", headers={"X-Requested-With": "vigil-gate"})
    assert ok.status_code == 200


def test_bearer_token_works_without_csrf_header(anon_client, operator, monkeypatch):
    monkeypatch.setattr("app.routers.stream.pipeline.trigger_gate_barrier", lambda *a, **k: True)
    token = anon_client.post("/api/auth/login", json={"username": "guard1", "password": "correct-horse-1"}).json()["token"]
    anon_client.cookies.clear()
    res = anon_client.post("/api/stream/gate/toggle", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200


def test_logout_clears_session(anon_client, operator):
    anon_client.post("/api/auth/login", json={"username": "guard1", "password": "correct-horse-1"})
    anon_client.post("/api/auth/logout")
    assert anon_client.get("/api/vehicles").status_code == 401


def test_websocket_rejects_anonymous(anon_client):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with anon_client.websocket_connect("/ws/live") as ws:
            ws.receive_json()


def test_websocket_accepts_logged_in(anon_client, operator):
    anon_client.post("/api/auth/login", json={"username": "guard1", "password": "correct-horse-1"})
    with anon_client.websocket_connect("/ws/live") as ws:
        assert ws.receive_json()["type"] == "CONNECTION_READY"


def test_only_admin_can_create_users(anon_client, operator):
    anon_client.post("/api/auth/login", json={"username": "guard1", "password": "correct-horse-1"})
    res = anon_client.post("/api/auth/users", json={"username": "x", "password": "longenough1"},
                           headers={"X-Requested-With": "vigil-gate"})
    assert res.status_code == 403
