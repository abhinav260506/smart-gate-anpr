import os
import time
import uuid
import logging
from pathlib import Path
from typing import Optional
import cv2
import numpy as np
from app.config import STORAGE_DIR, SNAPSHOT_RETENTION_DAYS

logger = logging.getLogger(__name__)

def save_snapshot(frame: np.ndarray, prefix: str = "vehicle") -> str:
    """Saves a frame/crop to disk and returns the relative URL path."""
    if frame is None or frame.size == 0:
        return ""
    filename = f"{prefix}_{uuid.uuid4().hex[:10]}.jpg"
    filepath = STORAGE_DIR / filename
    cv2.imwrite(str(filepath), frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return f"/static/snapshots/{filename}"

def cleanup_old_snapshots(max_age_days: Optional[int] = None) -> int:
    """Deletes snapshots older than max_age_days (defaults to SNAPSHOT_RETENTION_DAYS)."""
    days = max_age_days if max_age_days is not None else SNAPSHOT_RETENTION_DAYS
    cutoff_time = time.time() - (days * 86400)
    deleted_count = 0

    if not STORAGE_DIR.exists():
        return 0

    for file_path in STORAGE_DIR.iterdir():
        if file_path.is_file():
            try:
                mtime = file_path.stat().st_mtime
                if mtime < cutoff_time:
                    file_path.unlink()
                    deleted_count += 1
            except Exception as e:
                logger.warning(f"Failed to delete old snapshot {file_path}: {e}")

    if deleted_count > 0:
        logger.info(f"Cleaned up {deleted_count} snapshots older than {days} days.")
    return deleted_count
