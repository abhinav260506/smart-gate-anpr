import re
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, func
from pydantic import BaseModel
from app.database.connection import get_db
from app.database.models import GateEvent, Vehicle
from app.core.ingestion import pipeline
from app.core.security import require_user

router = APIRouter(prefix="/api/events", tags=["Gate Events"])

class ReviewActionSchema(BaseModel):
    action: str # MANUALLY_APPROVED | MANUALLY_DENIED
    reviewed_by: Optional[str] = "Security Officer"
    notes: Optional[str] = None
    open_barrier: Optional[bool] = True

class QuickWhitelistSchema(BaseModel):
    owner_name: str
    department: str
    phone_number: Optional[str] = None
    vehicle_type: Optional[str] = "Car"

@router.get("")
def list_events(
    status: Optional[str] = Query(None, description="Filter: AUTHORIZED | UNKNOWN | LOW_CONFIDENCE"),
    gate_id: Optional[str] = Query(None),
    event_source: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    q = db.query(GateEvent)
    if status:
        q = q.filter(GateEvent.authorization_status == status.upper())
    if gate_id:
        q = q.filter(GateEvent.gate_id == gate_id)
    if event_source:
        q = q.filter(GateEvent.event_source == event_source)

    total = q.count()
    events = q.order_by(GateEvent.timestamp.desc()).offset(offset).limit(limit).all()

    return {
        "total": total,
        "items": [e.to_dict() for e in events]
    }

@router.get("/vehicle/{plate_number}")
def get_vehicle_events(plate_number: str, limit: int = 20, db: Session = Depends(get_db)):
    """Fetch movement history (entry/exit events) for a specific vehicle plate number using indexed SQL queries."""
    clean_search = re.sub(r"[^A-Z0-9]", "", plate_number.upper()) if plate_number else ""
    if not clean_search:
        return {"plate_number": plate_number, "clean_plate": "", "total": 0, "events": []}

    q = db.query(GateEvent).filter(
        or_(
            GateEvent.normalized_plate == clean_search,
            GateEvent.plate_number == clean_search,
            func.replace(func.replace(func.upper(GateEvent.normalized_plate), " ", ""), "-", "") == clean_search,
            func.replace(func.replace(func.upper(GateEvent.plate_number), " ", ""), "-", "") == clean_search
        )
    ).order_by(GateEvent.timestamp.desc())

    total = q.count()
    events = q.limit(limit).all()

    return {
        "plate_number": plate_number,
        "clean_plate": clean_search,
        "total": total,
        "events": [e.to_dict() for e in events]
    }

@router.get("/{event_id}")
def get_event(event_id: int, db: Session = Depends(get_db)):
    event = db.query(GateEvent).filter(GateEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Gate event not found.")
    return event.to_dict()

@router.post("/{event_id}/review")
def review_event(event_id: int, payload: ReviewActionSchema, db: Session = Depends(get_db),
                 session: dict = Depends(require_user)):
    """Allows security guard to manually approve/deny entry for an UNKNOWN or LOW_CONFIDENCE vehicle."""
    event = db.query(GateEvent).filter(GateEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Gate event not found.")

    event.gate_action = payload.action
    # Record the logged-in operator, not a name supplied by the client
    event.reviewed_by = session.get("sub") or payload.reviewed_by
    event.review_notes = payload.notes
    db.commit()
    db.refresh(event)

    # If guard manually approved, trigger gate barrier open
    if payload.action == "MANUALLY_APPROVED" and payload.open_barrier:
        pipeline.trigger_gate_barrier(duration_sec=6, reason=f"guard approved event {event_id}")

    gate_info = pipeline.get_gate_state()

    # Broadcast update to dashboard
    pipeline.broadcast_event({
        "type": "EVENT_REVIEWED",
        "event": event.to_dict(),
        "gate_status": gate_info["status"]
    })

    return event.to_dict()

@router.post("/{event_id}/whitelist")
def quick_whitelist_from_event(event_id: int, payload: QuickWhitelistSchema, db: Session = Depends(get_db),
                               session: dict = Depends(require_user)):
    """One-click whitelist registration directly from an alert card or modal."""
    event = db.query(GateEvent).filter(GateEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Gate event not found.")

    clean_plate = event.normalized_plate
    existing = db.query(Vehicle).filter(Vehicle.plate_number == clean_plate).first()
    if not existing:
        new_veh = Vehicle(
            plate_number=clean_plate,
            owner_name=payload.owner_name,
            department=payload.department,
            phone_number=payload.phone_number,
            vehicle_type=payload.vehicle_type or event.vehicle_type,
            status="ACTIVE"
        )
        db.add(new_veh)

    event.authorization_status = "AUTHORIZED"
    event.gate_action = "MANUALLY_APPROVED"
    event.review_notes = f"Whitelisted as {payload.department} ({payload.owner_name})"
    event.reviewed_by = session.get("sub")
    db.commit()

    pipeline.trigger_gate_barrier(duration_sec=6, reason=f"guard approved event {event_id}")
    gate_info = pipeline.get_gate_state()

    pipeline.broadcast_event({
        "type": "EVENT_REVIEWED",
        "event": event.to_dict(),
        "gate_status": gate_info["status"]
    })

    return {"success": True, "event": event.to_dict()}
