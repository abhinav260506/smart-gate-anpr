import time
from app.core.ingestion import pipeline

def test_gate_initial_state():
    state = pipeline.get_gate_state()
    assert state["status"] in ("OPEN", "CLOSED")

def test_gate_trigger_and_duration():
    pipeline.trigger_gate_barrier(duration_sec=2)
    state = pipeline.get_gate_state()
    assert state["status"] == "OPEN"
    assert state["gate_open_until"] > time.time()

def test_gate_toggle(client):
    # Toggle to OPEN or CLOSED via API
    res = client.post("/api/stream/gate/toggle")
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["gate_status"] in ("OPEN", "CLOSED")
