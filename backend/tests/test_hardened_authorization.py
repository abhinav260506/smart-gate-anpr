import time
import uuid
import threading
import pytest
import numpy as np
import cv2
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import OperationalError, DatabaseError

from app.database.connection import Base
from app.database.models import Vehicle
from app.core.authorization import (
    FailSafeAuthorizationEngine,
    AuthorizationDecision,
    GateBarrierAction
)
from app.core.tracker import VehicleTracker
from app.core.temporal_voting import TemporalAggregator
from app.core.normalizer import validate_and_normalize_plate
from app.core.ocr_engine import OCREngine

from sqlalchemy.pool import StaticPool

@pytest.fixture
def auth_db_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    # Seed initial test data
    db = TestingSessionLocal()
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    v_active = Vehicle(
        plate_number="MH12AB1234",
        owner_name="Alice Engineer",
        department="Engineering",
        status="ACTIVE",
        valid_until=now + timedelta(days=30)
    )
    v_blocked = Vehicle(
        plate_number="TN01AB1234",
        owner_name="Blocked Attacker",
        department="Blacklisted",
        status="BLOCKED",
        valid_until=now + timedelta(days=30)
    )
    db.add_all([v_active, v_blocked])
    db.commit()
    db.close()

    yield TestingSessionLocal


@pytest.fixture
def auth_db(auth_db_factory):
    db = auth_db_factory()
    yield db
    db.close()


@pytest.fixture
def hardened_engine():
    return FailSafeAuthorizationEngine(
        min_auto_open_confidence=0.75,
        dedup_window_seconds=15.0,
        max_observation_age_seconds=5.0,
        trusted_service_tokens={"VIGIL_INTERNAL_SECRET_TOKEN"},
        trusted_cameras={"CAM_NORTH_01", "CAM_SOUTH_01", "DEFAULT_CCTV_CAM"}
    )


# ==============================================================================
# 1. CONCURRENCY & RACE CONDITION TESTS
# ==============================================================================

def test_concurrent_duplicate_authorization(hardened_engine, auth_db_factory):
    """
    RACE CONDITION TEST: 10 simultaneous threads query authorization for the exact
    same vehicle passing the gate.
    GUARANTEE: Exactly ONE thread receives OPEN; the remaining 9 receive HOLD_PREVENT_DUP.
    """
    results = []
    threads = []
    barrier = threading.Barrier(10)

    def worker():
        thread_db = auth_db_factory()
        try:
            barrier.wait()  # Synchronize all 10 threads to hit evaluate() at the exact same instant
            res = hardened_engine.evaluate(
                plate_number="MH12AB1234",
                confidence_score=0.92,
                db=thread_db,
                track_id=999,
                camera_id="CAM_NORTH_01"
            )
            results.append(res)
        finally:
            thread_db.close()

    for _ in range(10):
        t = threading.Thread(target=worker)
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    assert len(results) == 10
    open_count = sum(1 for r in results if r.gate_action == GateBarrierAction.OPEN)
    hold_dup_count = sum(1 for r in results if r.gate_action == GateBarrierAction.HOLD_PREVENT_DUP)

    assert open_count == 1, f"Expected exactly 1 OPEN actuation, got {open_count}"
    assert hold_dup_count == 9, f"Expected exactly 9 HOLD_PREVENT_DUP actuations, got {hold_dup_count}"
    assert all(r.decision == AuthorizationDecision.ALLOW for r in results)


def test_authorization_during_concurrent_status_change(hardened_engine, auth_db):
    """
    CONCURRENCY TEST: Administrative revocation while vehicle is at the gate.
    Initial state: ACTIVE. Admin blocks vehicle.
    Next authorization check must immediately see the latest committed state.
    """
    res1 = hardened_engine.evaluate("MH12AB1234", confidence_score=0.90, db=auth_db, track_id=101)
    assert res1.decision == AuthorizationDecision.ALLOW
    assert res1.gate_action == GateBarrierAction.OPEN

    # Administrative mutation: block vehicle
    veh = auth_db.query(Vehicle).filter(Vehicle.plate_number == "MH12AB1234").first()
    veh.status = "BLOCKED"
    auth_db.commit()

    # Next check with new track/event must fail closed to DENY
    res2 = hardened_engine.evaluate("MH12AB1234", confidence_score=0.90, db=auth_db, track_id=102)
    assert res2.decision == AuthorizationDecision.DENY
    assert res2.gate_action == GateBarrierAction.HOLD
    assert res2["rule_id"] == "R05"


# ==============================================================================
# 2. REPLAY & SERVICE TRUST BOUNDARY TESTS
# ==============================================================================

def test_replayed_authorization_event_rejected(hardened_engine, auth_db):
    """
    SECURITY TEST: Attacker captures legitimate nonce or observation timestamp and replays it.
    GUARANTEE: Duplicated nonce is rejected as a replay attack.
    """
    test_nonce = str(uuid.uuid4())

    # First legitimate observation
    res1 = hardened_engine.evaluate(
        plate_number="MH12AB1234",
        confidence_score=0.92,
        db=auth_db,
        track_id=1,
        camera_id="CAM_NORTH_01",
        nonce=test_nonce,
        observation_timestamp=time.time()
    )
    assert res1.decision == AuthorizationDecision.ALLOW

    # Replayed event with identical nonce
    res2 = hardened_engine.evaluate(
        plate_number="MH12AB1234",
        confidence_score=0.92,
        db=auth_db,
        track_id=2,
        camera_id="CAM_NORTH_01",
        nonce=test_nonce,
        observation_timestamp=time.time()
    )
    assert res2.decision == AuthorizationDecision.DENY
    assert res2.gate_action == GateBarrierAction.HOLD
    assert res2["rule_id"] == "R00_REPLAY"
    assert "Replay attack detected" in res2["reason"]


def test_stale_observation_rejected(hardened_engine, auth_db):
    """
    SECURITY TEST: An observation older than max_observation_age_seconds (5s) must be rejected.
    """
    stale_timestamp = time.time() - 15.0  # 15 seconds old
    res = hardened_engine.evaluate(
        plate_number="MH12AB1234",
        confidence_score=0.95,
        db=auth_db,
        observation_timestamp=stale_timestamp,
        camera_id="CAM_NORTH_01"
    )
    assert res.decision == AuthorizationDecision.DENY
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R00_REPLAY"
    assert "Stale observation rejected" in res["reason"]


def test_untrusted_service_token_rejected(hardened_engine, auth_db):
    """
    TRUST BOUNDARY TEST: Requests presenting an invalid microservice token must be rejected.
    """
    res = hardened_engine.evaluate(
        plate_number="MH12AB1234",
        confidence_score=0.95,
        db=auth_db,
        service_token="FORGED_OR_INVALID_TOKEN",
        camera_id="CAM_NORTH_01"
    )
    assert res.decision == AuthorizationDecision.DENY
    assert res["rule_id"] == "R00_AUTH"
    assert "Untrusted service token" in res["reason"]


def test_unregistered_camera_id_rejected(hardened_engine, auth_db):
    """
    TRUST BOUNDARY TEST: Perceptual inputs originating from an unrecognized camera ID are blocked.
    """
    res = hardened_engine.evaluate(
        plate_number="MH12AB1234",
        confidence_score=0.95,
        db=auth_db,
        camera_id="ROGUE_UNAUTHENTICATED_CAMERA_99"
    )
    assert res.decision == AuthorizationDecision.DENY
    assert res["rule_id"] == "R00_AUTH"
    assert "Untrusted or unregistered camera source" in res["reason"]


# ==============================================================================
# 3. ADVANCED FAILURE INJECTION TESTS
# ==============================================================================

def test_db_timeout_fails_closed(hardened_engine):
    """FAILURE INJECTION: Database OperationalError (timeout). Must fail closed to SYSTEM_ERROR / HOLD."""
    mock_db = MagicMock()
    mock_db.query.side_effect = OperationalError("statement timeout", params=None, orig=None)

    res = hardened_engine.evaluate("MH12AB1234", confidence_score=0.95, db=mock_db)
    assert res.decision == AuthorizationDecision.SYSTEM_ERROR
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R01"


def test_db_deadlock_and_pool_exhaustion_fails_closed(hardened_engine):
    """FAILURE INJECTION: Database deadlocks and pool exhaustion. Must fail closed."""
    mock_db = MagicMock()
    mock_db.query.side_effect = DatabaseError("deadlock detected on index lookup", params=None, orig=None)

    res = hardened_engine.evaluate("MH12AB1234", confidence_score=0.95, db=mock_db)
    assert res.decision == AuthorizationDecision.SYSTEM_ERROR
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R01"


# ==============================================================================
# 4. FUZZY MATCH ON BLOCKED CANDIDATE POLICY TEST
# ==============================================================================

def test_fuzzy_match_on_blocked_candidate_routes_to_manual_review(hardened_engine, auth_db):
    """
    SECURITY POLICY TEST: Detected plate TN01AB1235 is 1 edit distance from TN01AB1234 (which is BLOCKED).
    Because identity is uncertain, the system MUST NOT auto-deny, but MUST route to MANUAL_REVIEW.
    """
    res = hardened_engine.evaluate(
        plate_number="TN01AB1235",
        confidence_score=0.92,
        db=auth_db,
        camera_id="CAM_NORTH_01"
    )
    assert res.decision == AuthorizationDecision.MANUAL_REVIEW
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R12"
    assert res["is_fuzzy_match"] is True
    assert "Candidate status: BLOCKED" in res["reason"]


# ==============================================================================
# 5. CRYPTOGRAPHIC TAMPER-EVIDENT AUDIT HASH-CHAINING TESTS
# ==============================================================================

def test_audit_hash_chain_verification(hardened_engine, auth_db):
    """
    CRYPTOGRAPHIC AUDIT TEST: Verifies that sequential decisions build a mathematically
    verifiable hash chain H_i = SHA256(H_{i-1} || CanonicalEvent).
    """
    history = []
    plates = ["MH12AB1234", "KA01QQ7777", "TN01AB1235"]

    for idx, p in enumerate(plates):
        res = hardened_engine.evaluate(p, confidence_score=0.90, db=auth_db, track_id=idx + 1)
        history.append(dict(res))

    is_valid, err = FailSafeAuthorizationEngine.verify_audit_chain(history)
    assert is_valid is True, f"Audit chain verification failed: {err}"


def test_tampered_audit_chain_detected(hardened_engine, auth_db):
    """
    SECURITY TEST: An insider modifies an earlier decision in the audit log.
    The verification utility must detect the tampering and pinpoint the corrupted index.
    """
    history = []
    plates = ["MH12AB1234", "KA01QQ7777", "MH12AB1234"]

    for idx, p in enumerate(plates):
        res = hardened_engine.evaluate(p, confidence_score=0.90, db=auth_db, track_id=idx + 10)
        history.append(dict(res))

    # Malicious tampering: adversary changes a decision in record #1
    history[1]["decision"] = "ALLOW"

    is_valid, err = FailSafeAuthorizationEngine.verify_audit_chain(history)
    assert is_valid is False
    assert "Tampered event signature at index 1" in err


# ==============================================================================
# 6. END-TO-END PERCEPTION-TO-ACTUATION INTEGRATION TESTS
# ==============================================================================

def test_e2e_cctv_to_gate_authorized(auth_db):
    """
    END-TO-END INTEGRATION TEST:
    CCTV Frame -> Plate OCR -> Normalization -> Temporal Consensus -> Authorization -> Gate Barrier -> Hash Chain.
    """
    # 1. Perception & Tracking Simulation
    tracker = VehicleTracker(min_hits_to_confirm=1)
    dets = [{"bbox": (100, 150, 260, 280), "class_name": "car", "confidence": 0.95}]
    tracks = tracker.update(dets)
    track_id = tracks[0].track_id

    # 2. Multi-frame OCR & Consensus
    aggregator = TemporalAggregator(min_votes_required=3)
    raw_readings = ["MH12AB1234", "MH12AB1234", "MH12AB1234"]
    voted_res = None
    for r in raw_readings:
        norm = validate_and_normalize_plate(r)["normalized"]
        voted_res = aggregator.update(track_id=track_id, plate=norm, confidence=0.91)

    assert voted_res is not None
    assert voted_res["final_consensus"] == "MH12AB1234"

    # 3. Hardened Authorization Engine
    engine = FailSafeAuthorizationEngine()
    auth_res = engine.evaluate(
        plate_number=voted_res["final_consensus"],
        confidence_score=voted_res["aggregated_confidence"],
        db=auth_db,
        temporal_consensus_reached=True,
        track_id=track_id,
        camera_id="DEFAULT_CCTV_CAM"
    )

    # 4. Actuation & Audit Chain Verification
    assert auth_res.decision == AuthorizationDecision.ALLOW
    assert auth_res.gate_action == GateBarrierAction.OPEN
    assert auth_res["rule_id"] == "R10"
    assert len(auth_res["decision_audit_hash"]) == 64

    # Verify audit chain integrity
    is_valid, _ = FailSafeAuthorizationEngine.verify_audit_chain([dict(auth_res)])
    assert is_valid is True


def test_e2e_cctv_to_gate_unregistered_denied(auth_db):
    """
    END-TO-END INTEGRATION TEST:
    CCTV Frame of unregistered visitor -> High confidence consensus -> Strict DENY & HOLD.
    """
    tracker = VehicleTracker(min_hits_to_confirm=1)
    tracks = tracker.update([{"bbox": (100, 150, 260, 280), "class_name": "car", "confidence": 0.95}])
    track_id = tracks[0].track_id

    aggregator = TemporalAggregator(min_votes_required=3)
    for _ in range(3):
        voted_res = aggregator.update(track_id=track_id, plate="KA05ZZ9999", confidence=0.92)

    engine = FailSafeAuthorizationEngine()
    auth_res = engine.evaluate(
        plate_number=voted_res["final_consensus"],
        confidence_score=voted_res["aggregated_confidence"],
        db=auth_db,
        temporal_consensus_reached=True,
        track_id=track_id
    )

    assert auth_res.decision == AuthorizationDecision.DENY
    assert auth_res.gate_action == GateBarrierAction.HOLD
    assert auth_res["rule_id"] == "R13"
