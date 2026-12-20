from datetime import datetime, timedelta
import pytest
from app.core.authorization import evaluate_authorization
from app.database.models import Vehicle

def test_authorized_exact_match(db_session):
    veh = Vehicle(
        plate_number="MH12AB1234",
        owner_name="John Doe",
        department="Engineering",
        status="ACTIVE",
        valid_until=datetime.utcnow() + timedelta(days=30)
    )
    db_session.add(veh)
    db_session.commit()

    res = evaluate_authorization("MH12AB1234", confidence_score=0.92, db=db_session)
    assert res["status"] == "AUTHORIZED"
    assert res["action"] == "ALLOWED"
    assert res["is_fuzzy_match"] is False

def test_suspended_vehicle_denied(db_session):
    veh = Vehicle(
        plate_number="DL01XY9999",
        owner_name="Suspended User",
        department="Sales",
        status="SUSPENDED",
        valid_until=datetime.utcnow() + timedelta(days=30)
    )
    db_session.add(veh)
    db_session.commit()

    res = evaluate_authorization("DL01XY9999", confidence_score=0.95, db=db_session)
    assert res["status"] == "UNKNOWN"
    assert res["action"] == "DENIED"
    assert "SUSPENDED" in res["reason"]

def test_expired_pass_denied(db_session):
    veh = Vehicle(
        plate_number="KA05ZZ1111",
        owner_name="Expired Contractor",
        department="Contractor",
        status="ACTIVE",
        valid_until=datetime.utcnow() - timedelta(days=5)
    )
    db_session.add(veh)
    db_session.commit()

    res = evaluate_authorization("KA05ZZ1111", confidence_score=0.90, db=db_session)
    assert res["status"] == "UNKNOWN"
    assert res["action"] == "DENIED"
    assert "Expired" in res["reason"]

def test_fuzzy_match_requires_manual_review_never_auto_opens(db_session):
    veh = Vehicle(
        plate_number="MH12AB1234",
        owner_name="Alice Smith",
        department="HR",
        status="ACTIVE",
        valid_until=datetime.utcnow() + timedelta(days=30)
    )
    db_session.add(veh)
    db_session.commit()

    # 1 character off: MH12AB1238 instead of MH12AB1234
    res = evaluate_authorization("MH12AB1238", confidence_score=0.85, db=db_session)
    assert res["action"] == "MANUAL_REVIEW_PENDING"
    assert res["is_fuzzy_match"] is True

def test_substring_does_not_auto_authorize(db_session):
    veh = Vehicle(
        plate_number="MH12AB1234",
        owner_name="Alice Smith",
        department="HR",
        status="ACTIVE",
        valid_until=datetime.utcnow() + timedelta(days=30)
    )
    db_session.add(veh)
    db_session.commit()

    # Query with substring or superstring that is not within edit distance
    res = evaluate_authorization("MH12AB1234XYZ999", confidence_score=0.88, db=db_session)
    assert res["action"] != "ALLOWED"
    assert res["status"] != "AUTHORIZED"

def test_short_plate_guarded(db_session):
    res = evaluate_authorization("MH12", confidence_score=0.90, db=db_session)
    assert res["action"] == "MANUAL_REVIEW_PENDING"
    assert "too short" in res["reason"]

def test_unregistered_denied(db_session):
    res = evaluate_authorization("KA01AA9999", confidence_score=0.88, db=db_session)
    assert res["status"] == "UNKNOWN"
    assert res["action"] == "DENIED"
