import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.connection import Base
from app.database.models import Vehicle
from app.core.authorization import (
    FailSafeAuthorizationEngine,
    AuthorizationDecision,
    GateBarrierAction,
    evaluate_authorization
)

@pytest.fixture
def auth_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    # Seed test vehicles
    v_active = Vehicle(
        plate_number="MH12AB1234",
        owner_name="Alice Engineer",
        department="Engineering",
        status="ACTIVE",
        valid_until=now + timedelta(days=30)
    )
    v_suspended = Vehicle(
        plate_number="DL01XY9999",
        owner_name="Bad Actor",
        department="Operations",
        status="SUSPENDED",
        valid_until=now + timedelta(days=30)
    )
    v_blocked = Vehicle(
        plate_number="KA04BL0000",
        owner_name="Blacklisted Intruders",
        department="External",
        status="BLOCKED",
        valid_until=now + timedelta(days=30)
    )
    v_expired = Vehicle(
        plate_number="HR26EX1111",
        owner_name="Bob Contractor",
        department="Contractors",
        status="ACTIVE",
        valid_until=now - timedelta(days=2)
    )
    db.add_all([v_active, v_suspended, v_blocked, v_expired])
    db.commit()

    yield db
    db.close()


@pytest.fixture
def engine():
    return FailSafeAuthorizationEngine(min_auto_open_confidence=0.75, dedup_window_seconds=10.0)


# 1. Weak OCR confidence (<0.45) must never open gate (Rule R03)
def test_weak_ocr_routes_to_manual_review(engine, auth_db):
    res = engine.evaluate("MH12AB1234", confidence_score=0.38, db=auth_db)
    assert res.decision == AuthorizationDecision.MANUAL_REVIEW
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R03"
    assert "Weak OCR confidence" in res["reason"]


# 2. Ambiguous fuzzy match (edit distance = 1) must NEVER auto-open (Rule R12)
def test_ambiguous_fuzzy_match_never_opens_gate(engine, auth_db):
    # MH12AB1235 is off-by-one from active vehicle MH12AB1234
    res = engine.evaluate("MH12AB1235", confidence_score=0.92, db=auth_db)
    assert res.decision == AuthorizationDecision.MANUAL_REVIEW
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["is_fuzzy_match"] is True
    assert res["rule_id"] == "R12"
    assert "zero-trust policy strictly bars auto-open" in res["reason"]


# 3. Exact authorized match with high confidence grants ALLOW and OPEN (Rule R10)
def test_exact_authorized_plate_high_confidence(engine, auth_db):
    res = engine.evaluate("MH12AB1234", confidence_score=0.88, db=auth_db, track_id=101)
    assert res.decision == AuthorizationDecision.ALLOW
    assert res.gate_action == GateBarrierAction.OPEN
    assert res.is_allowed is True
    assert res["rule_id"] == "R10"
    assert res["vehicle"]["owner_name"] == "Alice Engineer"


# 4. Exact match with marginal confidence (0.45 <= conf < 0.75) requires guard review (Rule R09)
def test_exact_authorized_plate_marginal_confidence(engine, auth_db):
    res = engine.evaluate("MH12AB1234", confidence_score=0.62, db=auth_db)
    assert res.decision == AuthorizationDecision.MANUAL_REVIEW
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R09"
    assert "marginal confidence" in res["reason"]


# 5. Unknown unregistered vehicle with high confidence is DENIED (Rule R13)
def test_unknown_unregistered_vehicle_denied(engine, auth_db):
    res = engine.evaluate("KA01QQ7777", confidence_score=0.89, db=auth_db)
    assert res.decision == AuthorizationDecision.DENY
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R13"
    assert "NOT registered" in res["reason"]


# 6. Unknown unregistered vehicle with marginal confidence routes to MANUAL_REVIEW (Rule R14)
def test_unregistered_vehicle_marginal_confidence(engine, auth_db):
    res = engine.evaluate("KA01QQ7777", confidence_score=0.55, db=auth_db)
    assert res.decision == AuthorizationDecision.MANUAL_REVIEW
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R14"


# 7. Expired visitor pass is strictly DENIED (Rule R07)
def test_expired_visitor_pass_denied(engine, auth_db):
    res = engine.evaluate("HR26EX1111", confidence_score=0.95, db=auth_db)
    assert res.decision == AuthorizationDecision.DENY
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R07"
    assert "Expired" in res["reason"]


# 8. Suspended vehicle is strictly DENIED (Rule R06)
def test_suspended_vehicle_denied(engine, auth_db):
    res = engine.evaluate("DL01XY9999", confidence_score=0.95, db=auth_db)
    assert res.decision == AuthorizationDecision.DENY
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R06"
    assert "SUSPENDED" in res["reason"]


# 9. Blocked vehicle is strictly DENIED (Rule R05)
def test_blocked_vehicle_denied(engine, auth_db):
    res = engine.evaluate("KA04BL0000", confidence_score=0.95, db=auth_db)
    assert res.decision == AuthorizationDecision.DENY
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R05"
    assert "BLOCKED" in res["reason"]


# 10. Database failure produces safe fail-closed state (Rule R01)
def test_database_failure_fails_closed(engine):
    # Test with None DB session
    res_none = engine.evaluate("MH12AB1234", confidence_score=0.95, db=None)
    assert res_none.decision == AuthorizationDecision.SYSTEM_ERROR
    assert res_none.gate_action == GateBarrierAction.HOLD
    assert res_none["rule_id"] == "R01"

    # Test with throwing DB session
    mock_db = MagicMock()
    mock_db.query.side_effect = RuntimeError("Database connection timed out")
    res_err = engine.evaluate("MH12AB1234", confidence_score=0.95, db=mock_db)
    assert res_err.decision == AuthorizationDecision.SYSTEM_ERROR
    assert res_err.gate_action == GateBarrierAction.HOLD
    assert res_err["rule_id"] == "R01"
    assert "Fail-Closed" in res_err["reason"]


# 11. Multi-frame temporal consensus required before auto-open (Rule R04)
def test_temporal_consensus_requirement(engine, auth_db):
    res = engine.evaluate(
        "MH12AB1234",
        confidence_score=0.95,
        db=auth_db,
        temporal_consensus_reached=False
    )
    assert res.decision == AuthorizationDecision.MANUAL_REVIEW
    assert res.gate_action == GateBarrierAction.HOLD
    assert res["rule_id"] == "R04"
    assert "Temporal multi-frame consensus not yet reached" in res["reason"]


# 12. Duplicate event suppression prevents repeated barrier cycles (Rule R11)
def test_duplicate_event_suppressed(engine, auth_db):
    # First access evaluation: OPEN
    res1 = engine.evaluate("MH12AB1234", confidence_score=0.92, db=auth_db, track_id=555)
    assert res1.decision == AuthorizationDecision.ALLOW
    assert res1.gate_action == GateBarrierAction.OPEN
    assert res1["rule_id"] == "R10"
    assert res1["is_duplicate_suppressed"] is False

    # Second evaluation on same vehicle pass within 10s: HOLD_PREVENT_DUP
    res2 = engine.evaluate("MH12AB1234", confidence_score=0.92, db=auth_db, track_id=555)
    assert res2.decision == AuthorizationDecision.ALLOW
    assert res2.gate_action == GateBarrierAction.HOLD_PREVENT_DUP
    assert res2["rule_id"] == "R11"
    assert res2["is_duplicate_suppressed"] is True


# 13. Decision audit hash integrity: cryptographic hash chaining
def test_decision_audit_hash_integrity(engine, auth_db):
    fixed_time = datetime(2026, 9, 22, 12, 0, 0)
    # Testing deterministic hash chaining across consecutive decisions
    res1 = engine.evaluate("KA01QQ7777", confidence_score=0.90, db=auth_db, current_time=fixed_time, track_id=1)
    res2 = engine.evaluate("KA01QQ7777", confidence_score=0.90, db=auth_db, current_time=fixed_time, track_id=1)

    assert len(res1["decision_audit_hash"]) == 64
    assert len(res2["decision_audit_hash"]) == 64

    # Hash chaining guarantee: Event 2 references Event 1's hash as previous_audit_hash
    assert res2["previous_audit_hash"] == res1["decision_audit_hash"]

    # Verify cryptographic audit chain integrity
    is_valid, err = FailSafeAuthorizationEngine.verify_audit_chain([dict(res1), dict(res2)])
    assert is_valid is True, f"Audit chain verification failed: {err}"


# 14. Security Penetration Test: Fuzzy collision attack prevention
def test_fuzzy_collision_attack_prevention(engine, auth_db):
    # Attacker attempts off-by-one substitution to bypass gate
    malicious_variants = [
        "MH12AB1235", # Substitution '4' -> '5'
        "MH12AB123A", # Substitution '4' -> 'A'
        "NH12AB1234", # Substitution 'M' -> 'N'
    ]
    for variant in malicious_variants:
        res = engine.evaluate(variant, confidence_score=0.98, db=auth_db)
        # MUST NEVER open barrier automatically
        assert res.gate_action != GateBarrierAction.OPEN
        assert res.decision == AuthorizationDecision.MANUAL_REVIEW
        assert res["is_fuzzy_match"] is True


# 15. Security Penetration Test: Malicious SQL injection plate fails closed
def test_sql_injection_plate_fails_closed(engine, auth_db):
    malicious_inputs = [
        "' OR '1'='1",
        "MH12AB1234'; DROP TABLE vehicles; --",
        "'; EXEC xp_cmdshell('dir'); --",
        "<script>alert(1)</script>"
    ]
    for injection in malicious_inputs:
        res = engine.evaluate(injection, confidence_score=0.95, db=auth_db)
        # Engine sanitizes input: non-alphanumeric chars removed, plate becomes empty or short
        assert res.gate_action == GateBarrierAction.HOLD
        assert res.decision != AuthorizationDecision.ALLOW
