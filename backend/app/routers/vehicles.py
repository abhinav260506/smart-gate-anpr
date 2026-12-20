from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.database.connection import get_db
from app.database.models import Vehicle

router = APIRouter(prefix="/api/vehicles", tags=["Vehicles"])

class VehicleCreateSchema(BaseModel):
    plate_number: str
    owner_name: str
    department: str
    flat_unit: Optional[str] = None
    tower_block: Optional[str] = None
    phone_number: Optional[str] = None
    vehicle_type: Optional[str] = "Car"
    status: Optional[str] = "ACTIVE"
    valid_until: Optional[datetime] = None

class VehicleUpdateSchema(BaseModel):
    owner_name: Optional[str] = None
    department: Optional[str] = None
    flat_unit: Optional[str] = None
    tower_block: Optional[str] = None
    phone_number: Optional[str] = None
    vehicle_type: Optional[str] = None
    status: Optional[str] = None
    valid_until: Optional[datetime] = None

@router.get("")
def list_vehicles(
    query: Optional[str] = Query(None, description="Search by plate number, owner or department"),
    status: Optional[str] = Query(None, description="Filter by status (ACTIVE/SUSPENDED/TEMPORARY)"),
    db: Session = Depends(get_db)
):
    q = db.query(Vehicle)
    if status:
        q = q.filter(Vehicle.status == status.upper())
    if query:
        search_pattern = f"%{query.strip()}%"
        q = q.filter(
            (Vehicle.plate_number.ilike(search_pattern)) |
            (Vehicle.owner_name.ilike(search_pattern)) |
            (Vehicle.department.ilike(search_pattern))
        )
    vehicles = q.order_by(Vehicle.created_at.desc()).all()
    return [v.to_dict() for v in vehicles]

@router.post("")
def add_vehicle(payload: VehicleCreateSchema, db: Session = Depends(get_db)):
    clean_plate = payload.plate_number.replace(" ", "").upper()
    existing = db.query(Vehicle).filter(Vehicle.plate_number == clean_plate).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Vehicle with plate {clean_plate} is already registered.")

    vehicle = Vehicle(
        plate_number=clean_plate,
        owner_name=payload.owner_name,
        department=payload.department,
        flat_unit=payload.flat_unit,
        tower_block=payload.tower_block,
        phone_number=payload.phone_number,
        vehicle_type=payload.vehicle_type or "Car",
        status=payload.status or "ACTIVE",
        valid_until=payload.valid_until
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return vehicle.to_dict()

@router.put("/{vehicle_id}")
def update_vehicle(vehicle_id: int, payload: VehicleUpdateSchema, db: Session = Depends(get_db)):
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found.")

    if payload.owner_name is not None:
        vehicle.owner_name = payload.owner_name
    if payload.department is not None:
        vehicle.department = payload.department
    if payload.flat_unit is not None:
        vehicle.flat_unit = payload.flat_unit
    if payload.tower_block is not None:
        vehicle.tower_block = payload.tower_block
    if payload.phone_number is not None:
        vehicle.phone_number = payload.phone_number
    if payload.vehicle_type is not None:
        vehicle.vehicle_type = payload.vehicle_type
    if payload.status is not None:
        vehicle.status = payload.status
    if payload.valid_until is not None:
        vehicle.valid_until = payload.valid_until

    db.commit()
    db.refresh(vehicle)
    return vehicle.to_dict()

@router.delete("/{vehicle_id}")
def delete_vehicle(vehicle_id: int, db: Session = Depends(get_db)):
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
    db.delete(vehicle)
    db.commit()
    return {"success": True, "message": f"Vehicle {vehicle.plate_number} removed from whitelist."}
