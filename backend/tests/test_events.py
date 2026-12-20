from datetime import datetime
from app.database.models import GateEvent

def test_events_list_and_source_filter(client, db_session):
    ev1 = GateEvent(
        gate_id="GATE-01",
        plate_number="MH12AB1234",
        normalized_plate="MH12AB1234",
        confidence_score=0.95,
        event_source="LIVE_GATE_EVENT",
        authorization_status="AUTHORIZED",
        gate_action="ALLOWED"
    )
    ev2 = GateEvent(
        gate_id="GATE-01",
        plate_number="DL01XY9999",
        normalized_plate="DL01XY9999",
        confidence_score=0.88,
        event_source="INSPECTION",
        authorization_status="UNKNOWN",
        gate_action="DENIED"
    )
    db_session.add_all([ev1, ev2])
    db_session.commit()

    # List all
    res = client.get("/api/events")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2

    # Filter by event_source=INSPECTION
    res_inspect = client.get("/api/events?event_source=INSPECTION")
    assert res_inspect.status_code == 200
    inspect_data = res_inspect.json()
    assert inspect_data["total"] == 1
    assert inspect_data["items"][0]["event_source"] == "INSPECTION"

def test_vehicle_history_lookup(client, db_session):
    ev = GateEvent(
        gate_id="GATE-01",
        plate_number="MH 12 AB 1234",
        normalized_plate="MH12AB1234",
        confidence_score=0.91,
        event_source="LIVE_GATE_EVENT",
        authorization_status="AUTHORIZED",
        gate_action="ALLOWED"
    )
    db_session.add(ev)
    db_session.commit()

    res = client.get("/api/events/vehicle/MH12AB1234")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["events"][0]["normalized_plate"] == "MH12AB1234"
