"""
Central configuration.

Every setting can be overridden with an environment variable or a line in
`backend/.env` (copy `backend/.env.example` to get started). Real environment
variables win over values in `.env`.
"""
import os
from pathlib import Path

# Base Paths
BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

# Load backend/.env before reading any setting (no-op if the file or package is missing)
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env", override=False)
except ImportError:  # pragma: no cover - python-dotenv is in requirements.txt
    pass


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, "true" if default else "false").strip().lower() in ("1", "true", "yes", "on")


def _env_path(name: str, default: str) -> str:
    """Returns a path setting; relative paths are resolved against backend/."""
    raw = os.getenv(name, default).strip()
    if not raw:
        return ""
    p = Path(raw)
    if not p.is_absolute():
        p = BASE_DIR / p
    return str(p)


STORAGE_DIR = BASE_DIR / "static" / "snapshots"
DEMO_DIR = BASE_DIR / "static" / "demo"
SAMPLE_DIR = BASE_DIR / "static" / "samples"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"  # not publicly served

# Create required directories
for _d in (STORAGE_DIR, DEMO_DIR, SAMPLE_DIR, UPLOAD_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Database Configuration
# Defaults to SQLite for immediate zero-config plug-and-play; can be overridden via DATABASE_URL
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'anpr_security.db'}")

# Detection models
# VEHICLE_MODEL_PATH: YOLO weights used to find vehicles. The stock COCO model (yolov8n.pt)
#   works out of the box. A custom model works too if it has a class named "vehicle"
#   (or car/motorcycle/bus/truck).
# PLATE_MODEL_PATH: optional YOLO weights with a "license_plate" class. When set, plates are
#   located with this model first; the OCR/contour heuristics remain as a fallback.
VEHICLE_MODEL_PATH = _env_path("VEHICLE_MODEL_PATH", "yolov8n.pt")
PLATE_MODEL_PATH = _env_path("PLATE_MODEL_PATH", "")
VEHICLE_DETECTION_CONFIDENCE = float(os.getenv("VEHICLE_DETECTION_CONFIDENCE", "0.35"))
PLATE_DETECTION_CONFIDENCE = float(os.getenv("PLATE_DETECTION_CONFIDENCE", "0.30"))
# Live-camera detection zone: ignore vehicles that are too small (far away) or whose
# bottom edge is high in the frame (parked cars in the background). Both are fractions
# of the frame size. Set both to 0 to process every detected vehicle.
MIN_VEHICLE_WIDTH_RATIO = float(os.getenv("MIN_VEHICLE_WIDTH_RATIO", "0.10"))
DETECTION_ZONE_MIN_BOTTOM = float(os.getenv("DETECTION_ZONE_MIN_BOTTOM", "0.45"))

# ANPR & Vision Pipeline Settings
MIN_PLATE_CONFIDENCE = float(os.getenv("MIN_PLATE_CONFIDENCE", "0.65"))
MIN_OCR_CONFIDENCE = float(os.getenv("MIN_OCR_CONFIDENCE", "0.60"))
SHARPNESS_THRESHOLD = float(os.getenv("SHARPNESS_THRESHOLD", "30.0")) # Laplacian variance
CONTRAST_THRESHOLD_MIN_STD = float(os.getenv("CONTRAST_THRESHOLD_MIN_STD", "20.0"))
PLATE_MIN_WIDTH = int(os.getenv("PLATE_MIN_WIDTH", "60"))
PLATE_MIN_HEIGHT = int(os.getenv("PLATE_MIN_HEIGHT", "18"))
PLATE_ASPECT_RATIO_MIN = float(os.getenv("PLATE_ASPECT_RATIO_MIN", "1.4"))
PLATE_ASPECT_RATIO_MAX = float(os.getenv("PLATE_ASPECT_RATIO_MAX", "6.5"))
PLATE_TARGET_HEIGHT = int(os.getenv("PLATE_TARGET_HEIGHT", "64"))
TEMPORAL_VOTING_WINDOW = int(os.getenv("TEMPORAL_VOTING_WINDOW", "8")) # frames per vehicle track

# Gate & Access Control Settings
AUTO_OPEN_GATE = _env_bool("AUTO_OPEN_GATE", True)
GATE_OPEN_DURATION_SECONDS = int(os.getenv("GATE_OPEN_DURATION_SECONDS", "5"))
DEFAULT_GATE_ID = os.getenv("DEFAULT_GATE_ID", "MAIN-GATE-ENTRY")
MIN_PLATE_LENGTH = int(os.getenv("MIN_PLATE_LENGTH", "6"))
LEVENSHTEIN_THRESHOLD = int(os.getenv("LEVENSHTEIN_THRESHOLD", "2"))
# OCR confidence needed before a whitelisted plate opens the gate without a guard.
# Below it the event goes to manual review. Lowering it raises the risk of a misread
# plate opening the gate; see README "Tuning the confidence cutoff".
AUTO_OPEN_MIN_CONFIDENCE = float(os.getenv("AUTO_OPEN_MIN_CONFIDENCE", "0.75"))

# Barrier driver: "simulated" (default, no hardware) or "http_relay" (network relay board)
GATE_DRIVER = os.getenv("GATE_DRIVER", "simulated").strip().lower()
GATE_RELAY_OPEN_URL = os.getenv("GATE_RELAY_OPEN_URL", "")
GATE_RELAY_CLOSE_URL = os.getenv("GATE_RELAY_CLOSE_URL", "")
GATE_RELAY_METHOD = os.getenv("GATE_RELAY_METHOD", "GET").strip().upper()
GATE_RELAY_TIMEOUT_SECONDS = float(os.getenv("GATE_RELAY_TIMEOUT_SECONDS", "3"))

# Security & Network Settings
_cors_env = os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000")
CORS_ALLOWED_ORIGINS = [origin.strip() for origin in _cors_env.split(",") if origin.strip()]
# Most CCTV cameras live on the local network (192.168.x.x / 10.x.x.x). Set to true to allow them.
RTSP_ALLOW_LOCAL = _env_bool("RTSP_ALLOW_LOCAL", False)
RATE_LIMIT_STREAM_START_MAX_REQUESTS = int(os.getenv("RATE_LIMIT_STREAM_START_MAX_REQUESTS", "5"))
RATE_LIMIT_STREAM_START_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_STREAM_START_WINDOW_SECONDS", "60"))

# Authentication
# SECRET_KEY signs login sessions. If unset, a random key is generated and saved to
# backend/.secret_key so sessions survive restarts.
SECRET_KEY = os.getenv("SECRET_KEY", "")
SECRET_KEY_FILE = BASE_DIR / ".secret_key"
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
# Used only when the first admin account is created. If unset, a random password is
# generated and printed once in the server log.
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
SESSION_TTL_HOURS = float(os.getenv("SESSION_TTL_HOURS", "12"))
# Set to true when serving the dashboard over HTTPS
SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", False)
LOGIN_MAX_ATTEMPTS = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
LOGIN_LOCKOUT_SECONDS = int(os.getenv("LOGIN_LOCKOUT_SECONDS", "300"))

# Uploads
MAX_VIDEO_UPLOAD_MB = int(os.getenv("MAX_VIDEO_UPLOAD_MB", "200"))
MAX_IMAGE_UPLOAD_MB = int(os.getenv("MAX_IMAGE_UPLOAD_MB", "15"))
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

# Storage & Retention Settings
SNAPSHOT_RETENTION_DAYS = int(os.getenv("SNAPSHOT_RETENTION_DAYS", "30"))

# Allowed vehicle classes (COCO classes for vehicles: car=2, motorcycle=3, bus=5, truck=7)
VEHICLE_CLASS_IDS = [2, 3, 5, 7]
VEHICLE_CLASS_NAMES = {2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck"}
