import os
import time
import numpy as np
from pathlib import Path
from app.utils.storage import save_snapshot, cleanup_old_snapshots
from app.config import STORAGE_DIR

def test_save_snapshot():
    fake_img = np.zeros((50, 100, 3), dtype=np.uint8)
    url = save_snapshot(fake_img, prefix="test")
    assert url.startswith("/static/snapshots/test_")
    filename = url.split("/")[-1]
    saved_path = STORAGE_DIR / filename
    assert saved_path.exists()
    # Clean up test file
    saved_path.unlink()

def test_cleanup_old_snapshots(tmp_path, monkeypatch):
    # Point STORAGE_DIR to tmp_path for test isolation
    monkeypatch.setattr("app.utils.storage.STORAGE_DIR", tmp_path)

    old_file = tmp_path / "old_snapshot.jpg"
    old_file.write_text("dummy")
    # Set mtime to 35 days ago
    past_time = time.time() - (35 * 86400)
    os.utime(str(old_file), (past_time, past_time))

    new_file = tmp_path / "new_snapshot.jpg"
    new_file.write_text("dummy")

    deleted = cleanup_old_snapshots(max_age_days=30)
    assert deleted == 1
    assert not old_file.exists()
    assert new_file.exists()
