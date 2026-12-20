from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from app.database.connection import Base

class Vehicle(Base):
    """Organization Whitelist of Authorized Vehicles."""
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, index=True)
    plate_number = Column(String(32), unique=True, index=True, nullable=False)
    owner_name = Column(String(128), nullable=False)
    department = Column(String(128), nullable=False) # e.g. "IT Dept", "Admin", "Executive", "Contractor"
    flat_unit = Column(String(64), nullable=True)   # e.g. "A-304", "B-102" (community gate use)
    tower_block = Column(String(64), nullable=True) # e.g. "Tower Ashoka", "Block C" (community gate use)
    phone_number = Column(String(32), nullable=True)
    vehicle_type = Column(String(32), default="Car") # Car, SUV, Motorcycle, Truck, Bus
    status = Column(String(32), default="ACTIVE") # ACTIVE, SUSPENDED, TEMPORARY
    valid_until = Column(DateTime, nullable=True) # Expiry date for visitor/contractor passes
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "plate_number": self.plate_number,
            "owner_name": self.owner_name,
            "department": self.department,
            "flat_unit": self.flat_unit,
            "tower_block": self.tower_block,
            "phone_number": self.phone_number,
            "vehicle_type": self.vehicle_type,
            "status": self.status,
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class GateEvent(Base):
    """Audit log of vehicle ingress/egress events detected at CCTV gates."""
    __tablename__ = "gate_events"

    id = Column(Integer, primary_key=True, index=True)
    gate_id = Column(String(64), index=True, nullable=False) # e.g. "GATE-01-NORTH"
    track_id = Column(Integer, nullable=True) # Tracker ID for multi-frame aggregation
    plate_number = Column(String(32), index=True, nullable=False)
    normalized_plate = Column(String(32), index=True, nullable=False)
    confidence_score = Column(Float, nullable=False) # Combined detection + OCR confidence (0.0 to 1.0)
    vehicle_type = Column(String(32), default="Car")
    
    # Event source: LIVE_GATE_EVENT | INSPECTION | MANUAL_OVERRIDE
    event_source = Column(String(32), default="LIVE_GATE_EVENT", nullable=True, index=True)

    # AUTHORIZED | UNKNOWN | LOW_CONFIDENCE
    authorization_status = Column(String(32), index=True, nullable=False)
    
    # ALLOWED | DENIED | MANUAL_REVIEW_PENDING | MANUALLY_APPROVED | MANUALLY_DENIED
    gate_action = Column(String(32), nullable=False)
    
    vehicle_snapshot_url = Column(String(256), nullable=True)
    plate_crop_url = Column(String(256), nullable=True)
    
    # Security guard review details
    reviewed_by = Column(String(128), nullable=True)
    review_notes = Column(Text, nullable=True)
    
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "gate_id": self.gate_id,
            "track_id": self.track_id,
            "plate_number": self.plate_number,
            "normalized_plate": self.normalized_plate,
            "confidence_score": round(self.confidence_score, 3),
            "vehicle_type": self.vehicle_type,
            "event_source": self.event_source or "LIVE_GATE_EVENT",
            "authorization_status": self.authorization_status,
            "gate_action": self.gate_action,
            "vehicle_snapshot_url": self.vehicle_snapshot_url,
            "plate_crop_url": self.plate_crop_url,
            "reviewed_by": self.reviewed_by,
            "review_notes": self.review_notes,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
        }


class User(Base):
    """Dashboard / API operator account (security guard, admin)."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(32), default="admin", nullable=False)  # admin | guard
    is_active = Column(Integer, default=1, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login_at = Column(DateTime, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "role": self.role,
            "is_active": bool(self.is_active),
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
        }
