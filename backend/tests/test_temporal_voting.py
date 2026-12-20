import pytest
from app.core.temporal_voting import TemporalAggregator, VehicleTrackHistory

def test_temporal_voting_reaches_consensus():
    history = VehicleTrackHistory(track_id=1)
    # Simulate multiple frames with slight OCR variations
    history.add_reading("MH12AB1234", confidence=0.90)
    history.add_reading("MH12AB1234", confidence=0.92)
    history.add_reading("MH12AB123A", confidence=0.60) # 1 noisy frame
    history.add_reading("MH12AB1234", confidence=0.94)

    voted = history.vote_best_plate(min_samples=2)
    assert voted is not None
    plate, conf = voted
    assert plate == "MH12AB1234"
    assert conf > 0.80

def test_temporal_aggregator_resolves_and_locks():
    aggregator = TemporalAggregator(min_votes_required=2)
    # Frame 1: insufficient samples
    res1 = aggregator.update(track_id=10, plate="DL01XY9999", confidence=0.88)
    assert res1 is None

    # Frame 2: reaches consensus and resolves
    res2 = aggregator.update(track_id=10, plate="DL01XY9999", confidence=0.90)
    assert res2 is not None
    assert res2[0] == "DL01XY9999"

    # Frame 3: already resolved returns cached result without recalculating
    res3 = aggregator.update(track_id=10, plate="DL01XY9999", confidence=0.92)
    assert res3 == res2
