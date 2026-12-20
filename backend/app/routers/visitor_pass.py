from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.database.connection import get_db
from app.database.models import Vehicle

router = APIRouter(prefix="/api/visitors", tags=["Visitor Passes"])

# Validity presets in hours
VALIDITY_PRESETS = {
    "4h": 4,
    "12h": 12,
    "24h": 24,
    "48h": 48,
    "7d": 168,
}

class VisitorPassCreateSchema(BaseModel):
    plate_number: str
    visitor_name: str
    host_flat: str             # e.g. "A-304 Tower Ashoka"
    host_resident: str         # name of the resident issuing the pass
    phone_number: Optional[str] = None
    vehicle_type: Optional[str] = "Car (Sedan)"
    validity: Optional[str] = "24h"   # "4h" | "12h" | "24h" | "48h" | "7d"

@router.get("")
def list_visitor_passes(db: Session = Depends(get_db)):
    """Return all active visitor passes (TEMPORARY status, not yet expired)."""
    now = datetime.utcnow()
    visitors = (
        db.query(Vehicle)
        .filter(Vehicle.status == "TEMPORARY")
        .order_by(Vehicle.created_at.desc())
        .all()
    )
    result = []
    for v in visitors:
        d = v.to_dict()
        # Tag as expired if valid_until has passed
        d["is_expired"] = bool(v.valid_until and v.valid_until < now)
        result.append(d)
    return result

@router.post("")
def create_visitor_pass(payload: VisitorPassCreateSchema, db: Session = Depends(get_db)):
    """
    Generate a temporary visitor access pass.
    Creates a TEMPORARY Vehicle entry valid for the requested duration.
    """
    clean_plate = payload.plate_number.replace(" ", "").upper()

    # Check if plate already has an ACTIVE or TEMPORARY entry
    existing = db.query(Vehicle).filter(Vehicle.plate_number == clean_plate).first()
    if existing:
        if existing.status == "ACTIVE":
            raise HTTPException(
                status_code=400,
                detail=f"Plate {clean_plate} is already a permanent resident vehicle. No visitor pass needed."
            )
        if existing.status == "TEMPORARY":
            # Refresh the existing pass instead of creating a duplicate
            hours = VALIDITY_PRESETS.get(payload.validity or "24h", 24)
            existing.valid_until = datetime.utcnow() + timedelta(hours=hours)
            existing.owner_name = payload.visitor_name
            existing.department = f"VISITOR | Host: {payload.host_resident} | {payload.host_flat}"
            existing.flat_unit = payload.host_flat
            existing.tower_block = payload.host_resident
            existing.phone_number = payload.phone_number
            existing.vehicle_type = payload.vehicle_type or "Car (Sedan)"
            db.commit()
            db.refresh(existing)
            d = existing.to_dict()
            d["is_expired"] = False
            d["refreshed"] = True
            return d

    hours = VALIDITY_PRESETS.get(payload.validity or "24h", 24)
    valid_until = datetime.utcnow() + timedelta(hours=hours)

    vehicle = Vehicle(
        plate_number=clean_plate,
        owner_name=payload.visitor_name,
        department=f"VISITOR | Host: {payload.host_resident} | {payload.host_flat}",
        flat_unit=payload.host_flat,
        tower_block=payload.host_resident,
        phone_number=payload.phone_number,
        vehicle_type=payload.vehicle_type or "Car (Sedan)",
        status="TEMPORARY",
        valid_until=valid_until,
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    d = vehicle.to_dict()
    d["is_expired"] = False
    return d

@router.delete("/{vehicle_id}")
def revoke_visitor_pass(vehicle_id: int, db: Session = Depends(get_db)):
    """Revoke (delete) a visitor pass before its natural expiry."""
    vehicle = db.query(Vehicle).filter(
        Vehicle.id == vehicle_id,
        Vehicle.status == "TEMPORARY"
    ).first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Visitor pass not found.")
    plate = vehicle.plate_number
    db.delete(vehicle)
    db.commit()
    return {"success": True, "message": f"Visitor pass for {plate} has been revoked."}
