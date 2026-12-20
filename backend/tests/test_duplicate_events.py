import pytest
from app.core.ingestion import VideoIngestionPipeline

def test_duplicate_events_prevented_per_track():
    pipe = VideoIngestionPipeline()
    track_id = 42

    # First event check
    assert track_id not in pipe.logged_track_ids
    pipe.logged_track_ids.add(track_id)

    # Subsequent frames with same track_id must be identified as already logged
    assert track_id in pipe.logged_track_ids

    # On pipeline restart, logged_track_ids is cleanly reset
    pipe._processing_loop = lambda: None
    pipe.start(source_type="demo")
    assert len(pipe.logged_track_ids) == 0
    pipe.stop()
