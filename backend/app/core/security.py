"""
Authentication helpers: password hashing, signed session tokens, and the FastAPI
dependency that protects the API.

Sessions are HMAC-SHA256 signed tokens (no extra dependencies). The dashboard keeps the
token in an HttpOnly cookie, so it also reaches <img> tags, the MJPEG stream and the
WebSocket. Scripts can send it as `Authorization: Bearer <token>` instead.

Cookie-authenticated requests that change state must carry the header
`X-Requested-With: vigil-gate`. Browsers refuse to add custom headers on cross-site
requests without a CORS preflight, so this blocks CSRF from other sites.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from typing import Dict, Optional

from fastapi import HTTPException, Request, WebSocket, status

from app import config

logger = logging.getLogger(__name__)

SESSION_COOKIE = "vg_session"
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "vigil-gate"
_PBKDF2_ITERATIONS = 240_000


# ---------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------- secret key
_secret_cache: Optional[bytes] = None


def _secret_key() -> bytes:
    global _secret_cache
    if _secret_cache is not None:
        return _secret_cache
    if config.SECRET_KEY:
        _secret_cache = config.SECRET_KEY.encode("utf-8")
        return _secret_cache
    path = config.SECRET_KEY_FILE
    try:
        if path.exists():
            _secret_cache = path.read_text(encoding="utf-8").strip().encode("utf-8")
        if not _secret_cache:
            key = secrets.token_urlsafe(48)
            path.write_text(key, encoding="utf-8")
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            _secret_cache = key.encode("utf-8")
            logger.info(f"Generated new session signing key at {path}")
    except OSError as e:
        logger.warning(f"Could not persist secret key ({e}); sessions will reset on restart.")
        _secret_cache = secrets.token_urlsafe(48).encode("utf-8")
    return _secret_cache


# ---------------------------------------------------------------- tokens
def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def create_session_token(username: str, role: str, ttl_hours: Optional[float] = None) -> str:
    ttl = (ttl_hours if ttl_hours is not None else config.SESSION_TTL_HOURS) * 3600
    payload = {"sub": username, "role": role, "exp": int(time.time() + ttl), "jti": secrets.token_hex(8)}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64(hmac.new(_secret_key(), body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def decode_session_token(token: str) -> Optional[Dict]:
    try:
        body, sig = token.split(".", 1)
        expected = _b64(hmac.new(_secret_key(), body.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(_unb64(body))
        if int(payload.get("exp", 0)) < time.time():
            return None
        return payload
    except Exception:
        return None


# ---------------------------------------------------------------- login throttling
class LoginThrottle:
    """Locks a username+client pair out after too many failed logins."""

    def __init__(self):
        self._lock = threading.Lock()
        self._failures: Dict[str, list] = {}

    def _key(self, username: str, client: str) -> str:
        return f"{username.lower()}|{client}"

    def check(self, username: str, client: str) -> None:
        now = time.time()
        with self._lock:
            recent = [t for t in self._failures.get(self._key(username, client), []) if now - t < config.LOGIN_LOCKOUT_SECONDS]
            self._failures[self._key(username, client)] = recent
            if len(recent) >= config.LOGIN_MAX_ATTEMPTS:
                raise HTTPException(status_code=429, detail="Too many failed logins. Try again in a few minutes.")

    def fail(self, username: str, client: str) -> None:
        with self._lock:
            self._failures.setdefault(self._key(username, client), []).append(time.time())

    def reset(self, username: str, client: str) -> None:
        with self._lock:
            self._failures.pop(self._key(username, client), None)


login_throttle = LoginThrottle()


# ---------------------------------------------------------------- dependencies
def _token_from_headers(authorization: Optional[str]) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def require_user(request: Request) -> Dict:
    """FastAPI dependency: returns the session payload or raises 401/403."""
    bearer = _token_from_headers(request.headers.get("authorization"))
    token = bearer or request.cookies.get(SESSION_COOKIE)
    payload = decode_session_token(token) if token else None
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required",
                            headers={"WWW-Authenticate": "Bearer"})
    # CSRF guard for cookie sessions (bearer tokens are not sent automatically by browsers)
    if not bearer and request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get(CSRF_HEADER, "").lower() != CSRF_VALUE:
            raise HTTPException(status_code=403, detail="Missing X-Requested-With header")
    return payload


def require_admin(request: Request) -> Dict:
    payload = require_user(request)
    if payload.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return payload


def websocket_user(websocket: WebSocket) -> Optional[Dict]:
    """Returns the session payload for a WebSocket handshake, or None."""
    token = websocket.cookies.get(SESSION_COOKIE) or websocket.query_params.get("token")
    return decode_session_token(token) if token else None
