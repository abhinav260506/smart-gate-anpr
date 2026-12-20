import asyncio
import logging
from app.utils.storage import cleanup_old_snapshots

logger = logging.getLogger(__name__)

class SnapshotCleanupScheduler:
    """Runs periodic background cleanup of old snapshot files."""
    def __init__(self, interval_seconds: int = 86400):
        self.interval_seconds = interval_seconds
        self._task: asyncio.Task = None
        self._running = False

    async def _loop(self):
        logger.info("Snapshot cleanup scheduler started.")
        while self._running:
            try:
                # Run sync file cleanup in thread pool to not block asyncio loop
                await asyncio.to_thread(cleanup_old_snapshots)
            except Exception as e:
                logger.error(f"Error during snapshot cleanup: {e}")

            try:
                await asyncio.sleep(self.interval_seconds)
            except asyncio.CancelledError:
                break
        logger.info("Snapshot cleanup scheduler stopped.")

    def start(self):
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._loop())

    def stop(self):
        if self._running:
            self._running = False
            if self._task and not self._task.done():
                self._task.cancel()

cleanup_scheduler = SnapshotCleanupScheduler()
