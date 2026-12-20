import time
import ipaddress
import socket
from collections import deque
from pathlib import Path
from urllib.parse import urlparse
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel
from app.config import (
    UPLOAD_DIR,
    MAX_VIDEO_UPLOAD_MB,
    ALLOWED_VIDEO_EXTENSIONS,
    GATE_OPEN_DURATION_SECONDS,
    RTSP_ALLOW_LOCAL,
    RATE_LIMIT_STREAM_START_MAX_REQUESTS,
    RATE_LIMIT_STREAM_START_WINDOW_SECONDS,
)
from app.core.ingestion import pipeline
from app.utils.uploads import checked_extension, save_upload_limited

router = APIRouter(prefix="/api/stream", tags=["Live Stream"])

class StreamControlSchema(BaseModel):
    source_type: str = "demo" # demo | webcam | file | rtsp
    source_uri: str = ""

_start_request_timestamps = deque()

def _check_rate_limit():
    now = time.time()
    while _start_request_timestamps and now - _start_request_timestamps[0] > RATE_LIMIT_STREAM_START_WINDOW_SECONDS:
        _start_request_timestamps.popleft()
    if len(_start_request_timestamps) >= RATE_LIMIT_STREAM_START_MAX_REQUESTS:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: maximum {RATE_LIMIT_STREAM_START_MAX_REQUESTS} stream starts per {RATE_LIMIT_STREAM_START_WINDOW_SECONDS}s"
        )
    _start_request_timestamps.append(now)

def is_ip_private(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
    except ValueError:
        return False

def validate_rtsp_url(uri: str, allow_local: bool = False) -> None:
    if not uri:
        raise HTTPException(status_code=400, detail="RTSP source_uri cannot be empty")
    parsed = urlparse(uri)
    if parsed.scheme.lower() not in ("rtsp", "rtsps"):
        raise HTTPException(status_code=400, detail="Invalid RTSP scheme; must be rtsp:// or rtsps://")
    
    hostname = parsed.hostname
    if not hostname:
        raise HTTPException(status_code=400, detail="RTSP URL must contain a valid hostname or IP")
    
    if not allow_local:
        if hostname.lower() in ("localhost", "127.0.0.1", "::1"):
            raise HTTPException(status_code=400, detail="Localhost RTSP streams are blocked by security policy")
        if is_ip_private(hostname):
            raise HTTPException(status_code=400, detail=f"Private IP RTSP streams ({hostname}) are blocked by security policy")
        try:
            resolved_ip = socket.gethostbyname(hostname)
            if is_ip_private(resolved_ip):
                raise HTTPException(status_code=400, detail=f"RTSP host resolves to private IP ({resolved_ip}) and is blocked")
        except socket.gaierror:
            pass

def generate_mjpeg_stream():
    """Generator yielding multipart JPEG frames for browser <img> tags."""
    while True:
        if pipeline.current_frame_jpeg:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + pipeline.current_frame_jpeg + b'\r\n')
        # ~25 FPS
        time.sleep(0.04)

@router.get("/video_feed")
def video_feed():
    """MJPEG live camera stream endpoint."""
    return StreamingResponse(
        generate_mjpeg_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )

@router.get("/status")
def get_stream_status():
    gate_state = pipeline.get_gate_state()
    return {
        "is_running": pipeline.is_running,
        "source_type": pipeline.source_type,
        "source_uri": pipeline.source_uri,
        "gate_status": gate_state["status"]
    }

@router.post("/start")
def start_stream(payload: StreamControlSchema):
    _check_rate_limit()

    if payload.source_type not in ("demo", "webcam", "file", "rtsp"):
        raise HTTPException(status_code=400, detail="source_type must be one of: demo, webcam, file, rtsp")
    if payload.source_type == "rtsp":
        validate_rtsp_url(payload.source_uri, allow_local=RTSP_ALLOW_LOCAL)
    elif payload.source_type == "webcam":
        if payload.source_uri and not payload.source_uri.isdigit():
            raise HTTPException(status_code=400, detail="Webcam source_uri must be a camera index such as 0 or 1")
    elif payload.source_type == "file":
        # Only previously uploaded videos may be replayed; never arbitrary server paths/URLs
        candidate = Path(payload.source_uri or "").resolve()
        if candidate.parent != UPLOAD_DIR.resolve() or not candidate.is_file():
            raise HTTPException(status_code=400, detail="Use the upload endpoint to play a video file")

    pipeline.start(source_type=payload.source_type, source_uri=payload.source_uri)
    return {
        "success": True,
        "message": f"Stream started using source: {payload.source_type}",
        "status": get_stream_status()
    }

@router.post("/stop")
def stop_stream():
    pipeline.stop()
    return {"success": True, "message": "Stream stopped."}

@router.post("/gate/toggle")
def toggle_barrier():
    """Manual override for security guard to open or close barrier arm."""
    if pipeline.get_gate_state()["status"] == "OPEN":
        ok = pipeline.close_gate_barrier(reason="manual override")
    else:
        ok = pipeline.trigger_gate_barrier(duration_sec=max(GATE_OPEN_DURATION_SECONDS, 7), reason="manual override")
    if not ok:
        raise HTTPException(status_code=502, detail=f"Gate hardware did not respond: {pipeline.last_gate_error}")

    state = pipeline.get_gate_state()
    pipeline.broadcast_event({
        "type": "GATE_STATUS_UPDATE",
        "status": state["status"],
        "gate_open_until": state["gate_open_until"],
        "manual_override": True
    })
    return {"success": True, "gate_status": state["status"]}

@router.get("/gate/driver")
def gate_driver_info():
    """Which barrier driver is active (simulated or real hardware) and its last error."""
    return {**pipeline.gate_driver.describe(), "last_error": pipeline.last_gate_error}

def _is_readable_video(path: Path) -> bool:
    import cv2
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            return False
        ok, frame = cap.read()
        return bool(ok and frame is not None)
    finally:
        cap.release()

@router.post("/upload")
async def upload_video(file: UploadFile = File(...)):
    """Uploads a recorded CCTV or smartphone video to run through the ANPR pipeline.

    The file is stored under a random server-chosen name (the client's filename is
    never used as a path), limited to MAX_VIDEO_UPLOAD_MB, and must decode as video.
    """
    _check_rate_limit()
    ext = checked_extension(file.filename, ALLOWED_VIDEO_EXTENSIONS)
    target_path = await save_upload_limited(file, UPLOAD_DIR, ext, MAX_VIDEO_UPLOAD_MB, prefix="video")

    if not _is_readable_video(target_path):
        target_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="The file could not be decoded as a video.")

    # Automatically switch pipeline to this uploaded file
    # Run in a worker thread: stopping the previous video can take a moment, and this
    # async route would otherwise block every other request while it waits.
    await run_in_threadpool(pipeline.start, source_type="file", source_uri=str(target_path))

    # Keep only the video that is now playing
    for old in UPLOAD_DIR.glob("video_*"):
        if old != target_path:
            try:
                old.unlink()
            except OSError:
                pass

    return {
        "success": True,
        "filename": Path(file.filename or "").name,
        "message": "Video uploaded and ANPR processing started."
    }
