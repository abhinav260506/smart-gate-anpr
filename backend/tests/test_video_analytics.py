import cv2
import numpy as np
import pytest
from typing import List, Tuple

from app.core.tracker import VehicleTracker, RobustVehicleTracker, TrackState, calculate_iou
from app.core.temporal_voting import TemporalAggregator, VehicleTrackHistory, ConsensusResult

# Helper to generate synthetic test plate images
def create_test_plate_crop(text: str = "MH12AB1234", blur: bool = False, aspect_ratio: float = 3.5) -> np.ndarray:
    height = 60
    width = int(height * aspect_ratio)
    img = np.ones((height, width, 3), dtype=np.uint8) * 240
    # Add high contrast border and text
    cv2.rectangle(img, (2, 2), (width - 3, height - 3), (0, 0, 0), 2)
    cv2.putText(img, text, (10, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
    if blur:
        img = cv2.GaussianBlur(img, (25, 25), 0)
    return img


# 1. Single vehicle across many frames: ID stability & lifecycle
def test_single_vehicle_across_many_frames():
    tracker = VehicleTracker(min_hits_to_confirm=2)
    track_ids_seen = []

    # Vehicle moves across 35 frames with steady motion
    for f in range(35):
        x1 = 100 + f * 5
        y1 = 200 + f * 2
        detections = [{
            "bbox": (x1, y1, x1 + 120, y1 + 90),
            "class_name": "car",
            "confidence": 0.95
        }]
        tracks = tracker.update(detections)
        if f == 0:
            # First detection hit is TENTATIVE (noise filter)
            assert len(tracks) == 0
            assert 1 in tracker.tracks
            assert tracker.tracks[1].state == TrackState.TENTATIVE
        else:
            # Confirmed ACTIVE from 2nd hit onwards
            assert len(tracks) == 1
            track_ids_seen.append(tracks[0].track_id)
            assert tracks[0].state in (TrackState.ACTIVE, TrackState.RESOLVED)

    # All confirmed frames track the exact same ID
    assert len(set(track_ids_seen)) == 1
    assert track_ids_seen[0] == 1


# 2. Multiple vehicles simultaneous in frame
def test_multiple_vehicles_simultaneous():
    tracker = VehicleTracker(min_hits_to_confirm=1)

    # Two vehicles in parallel lanes
    for f in range(15):
        dets = [
            {"bbox": (50, 100 + f * 4, 150, 200 + f * 4), "class_name": "car", "confidence": 0.92},
            {"bbox": (300, 120 + f * 4, 400, 220 + f * 4), "class_name": "truck", "confidence": 0.91}
        ]
        tracks = tracker.update(dets)
        assert len(tracks) == 2

    # Two distinct IDs confirmed
    ids = {t.track_id for t in tracks}
    assert len(ids) == 2


# 3. Vehicles crossing paths: no ID swap
def test_vehicles_crossing_paths():
    tracker = VehicleTracker(iou_threshold=0.15, min_hits_to_confirm=1)

    # Car 1 moves Left -> Right: x starts at 50, moves +20px per frame
    # Car 2 moves Right -> Left: x starts at 450, moves -20px per frame
    # They intersect near frame 10 (x ~ 250) and continue on
    for f in range(21):
        c1_x = 50 + f * 20
        c2_x = 450 - f * 20
        y = 150

        dets = [
            {"bbox": (c1_x, y, c1_x + 100, y + 80), "class_name": "car", "confidence": 0.95},
            {"bbox": (c2_x, y, c2_x + 100, y + 80), "class_name": "car", "confidence": 0.95}
        ]
        tracks = tracker.update(dets)
        assert len(tracks) == 2

        # Verify both tracks are present
        track_map = {t.track_id: t for t in tracks}
        assert 1 in track_map
        assert 2 in track_map

        # Verify that track 1 follows Car 1's trajectory and track 2 follows Car 2's trajectory
        # Zero ID swap across the entire crossing sequence!
        assert track_map[1].bbox[0] == c1_x
        assert track_map[2].bbox[0] == c2_x


# 4. Tailgating / close following
def test_tailgating_close_following():
    tracker = VehicleTracker(min_hits_to_confirm=1)

    # Lead car at y=200, following car at y=290 (close vertical distance < 90px)
    for f in range(12):
        lead_y = 200 + f * 5
        tail_y = 290 + f * 5
        dets = [
            {"bbox": (150, lead_y, 250, lead_y + 80), "class_name": "car", "confidence": 0.94},
            {"bbox": (150, tail_y, 250, tail_y + 80), "class_name": "car", "confidence": 0.93}
        ]
        tracks = tracker.update(dets)
        assert len(tracks) == 2
        # Verify tracks remain distinct
        lead_t = min(tracks, key=lambda t: t.bbox[1])
        tail_t = max(tracks, key=lambda t: t.bbox[1])
        assert lead_t.track_id != tail_t.track_id


# 5. Temporary plate occlusion
def test_temporary_plate_occlusion():
    history = VehicleTrackHistory(track_id=5)

    # Frames 1-3: clear readings
    assert history.add_reading("DL01AB1234", confidence=0.88, quality_score=0.9)
    assert history.add_reading("DL01AB1234", confidence=0.89, quality_score=0.9)

    # Frames 4-7: plate occluded (no readings admitted / empty crops)
    # The history buffer retains earlier readings without resetting
    assert len(history.readings) == 2

    # Frame 8: occlusion clears, reading resumes
    assert history.add_reading("DL01AB1234", confidence=0.91, quality_score=0.9)
    assert len(history.readings) == 3

    voted = history.vote_best_plate(min_concordant=3, min_accumulated_weight=2.0)
    assert voted is not None
    assert voted["final_consensus"] == "DL01AB1234"


# 6. Missed detections: Kalman coasting recovery
def test_missed_detections_kalman_coasting():
    tracker = VehicleTracker(max_lost_frames=10, min_hits_to_confirm=1)

    # Frames 1-3: vehicle detected moving +10px/frame
    for f in range(3):
        x = 100 + f * 10
        tracker.update([{"bbox": (x, 150, x + 80, 220), "class_name": "car", "confidence": 0.92}])

    original_id = list(tracker.tracks.keys())[0]
    assert tracker.tracks[original_id].state == TrackState.ACTIVE

    # Frames 4-6: complete detection blackout (e.g. camera glitch)
    for _ in range(3):
        active = tracker.update([])
        assert original_id in tracker.tracks
        assert tracker.tracks[original_id].state == TrackState.COASTING
        assert tracker.tracks[original_id].lost_frames > 0

    # Frame 7: detection reappears at predicted position
    reappear_x = 100 + 6 * 10  # ~160
    recovered_tracks = tracker.update([
        {"bbox": (reappear_x, 150, reappear_x + 80, 220), "class_name": "car", "confidence": 0.90}
    ])
    assert len(recovered_tracks) == 1
    assert recovered_tracks[0].track_id == original_id
    assert recovered_tracks[0].state == TrackState.ACTIVE
    assert recovered_tracks[0].lost_frames == 0


# 7. Quality gating: rejection of low-quality / blurry plate crops
def test_temporary_ocr_failure_rejection():
    history = VehicleTrackHistory(track_id=7)

    # 1. Severely blurry crop (variance < 35)
    blurry_crop = create_test_plate_crop("MH12XX0000", blur=True)
    admitted_blur = history.add_reading("MH12XX0000", confidence=0.45, crop_img=blurry_crop)
    assert admitted_blur is False
    assert len(history.readings) == 0

    # 2. Extreme aspect ratio crop (aspect ratio = 0.5, tall square)
    bad_ar_crop = np.ones((100, 50, 3), dtype=np.uint8) * 200
    admitted_ar = history.add_reading("MH12XX0000", confidence=0.50, crop_img=bad_ar_crop)
    assert admitted_ar is False
    assert len(history.readings) == 0

    # 3. High quality sharp crop passes
    sharp_crop = create_test_plate_crop("MH12XX0000", blur=False, aspect_ratio=3.5)
    admitted_sharp = history.add_reading("MH12XX0000", confidence=0.92, crop_img=sharp_crop)
    assert admitted_sharp is True
    assert len(history.readings) == 1


# 8. Sufficient evidence threshold: consensus gate
def test_sufficient_evidence_threshold():
    history = VehicleTrackHistory(track_id=8)

    # 1st reading (weight ~ 0.85 * 0.97 ~ 0.82) -> Insufficient
    history.add_reading("KA05MJ1111", confidence=0.85, quality_score=0.9)
    assert history.vote_best_plate(min_concordant=3, min_accumulated_weight=2.2) is None

    # 2nd reading (accumulated weight ~ 1.65) -> Still insufficient
    history.add_reading("KA05MJ1111", confidence=0.86, quality_score=0.9)
    assert history.vote_best_plate(min_concordant=3, min_accumulated_weight=2.2) is None

    # 3rd reading -> Sufficient evidence threshold met!
    history.add_reading("KA05MJ1111", confidence=0.88, quality_score=0.9)
    res = history.vote_best_plate(min_concordant=3, min_accumulated_weight=2.2)
    assert res is not None
    assert res["final_consensus"] == "KA05MJ1111"
    assert res["sufficient_evidence"] is True
    assert res["concordant_count"] == 3
    assert res["accumulated_weight"] >= 2.2


# 9. Duplicate event suppression: stationary vehicle
def test_duplicate_event_suppression():
    aggregator = TemporalAggregator(min_votes_required=3)

    # Vehicle approaches and stays stationary in gate ROI for 40 frames
    resolution_events = []
    for f in range(40):
        conf = 0.90 + (f % 5) * 0.01
        res = aggregator.update(track_id=22, plate="HR26DK8888", confidence=conf, quality_score=0.9)
        if res is not None:
            resolution_events.append(res)

    # Frame 1 and 2: None
    # Frame 3: First resolution reached
    # Frames 4-40: Returns cached resolution without re-voting or creating new track results
    assert len(resolution_events) == 38
    first_res = resolution_events[0]
    for subsequent_res in resolution_events[1:]:
        assert subsequent_res is first_res
        assert subsequent_res["final_consensus"] == "HR26DK8888"


# 10. Vehicle isolation: two vehicles never merged into one event
def test_two_vehicles_never_merged():
    aggregator = TemporalAggregator(min_votes_required=3)

    # Vehicle A (track 101) with plate DL08CA1001
    for _ in range(3):
        resA = aggregator.update(track_id=101, plate="DL08CA1001", confidence=0.92, quality_score=0.9)

    # Vehicle B (track 102) with plate MH02EE2002
    for _ in range(3):
        resB = aggregator.update(track_id=102, plate="MH02EE2002", confidence=0.91, quality_score=0.9)

    assert resA is not None
    assert resB is not None
    assert resA["final_consensus"] == "DL08CA1001"
    assert resB["final_consensus"] == "MH02EE2002"
    assert resA["final_consensus"] != resB["final_consensus"]

    # Verify track history isolation
    trackA = aggregator.tracks[101]
    trackB = aggregator.tracks[102]
    assert all(r["normalized_ocr"] == "DL08CA1001" for r in trackA.readings)
    assert all(r["normalized_ocr"] == "MH02EE2002" for r in trackB.readings)


# 11. Track timeout failure handling: fails closed to MANUAL_REVIEW_PENDING
def test_timeout_failure_routing():
    aggregator = TemporalAggregator(ttl_seconds=5.0, min_votes_required=3)

    # Vehicle enters, generates only 1 reading (insufficient evidence)
    start_time = 1000.0
    aggregator.update(track_id=301, plate="UP16ZZ1234", confidence=0.70, quality_score=0.8)
    # Manually backdate last_seen to simulate elapsed time > ttl_seconds
    aggregator.tracks[301].last_seen = start_time

    # Simulate checking timeouts 6 seconds later
    timed_out = aggregator.check_timeouts(current_time=start_time + 6.0)
    assert len(timed_out) == 1

    tid, timeout_res = timed_out[0]
    assert tid == 301
    assert timeout_res["timed_out"] is True
    assert timeout_res["requires_manual_review"] is True
    assert timeout_res["authorization_status"] == "MANUAL_REVIEW_PENDING"
    assert timeout_res["final_consensus"] == "UP16ZZ1234"
    assert timeout_res["sufficient_evidence"] is False
    assert aggregator.tracks[301].is_resolved is True
