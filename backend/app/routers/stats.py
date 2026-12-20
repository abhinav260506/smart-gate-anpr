from datetime import datetime, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database.connection import get_db
from app.database.models import GateEvent, Vehicle

router = APIRouter(prefix="/api/stats", tags=["Analytics & Stats"])

@router.get("")
def get_dashboard_statistics(db: Session = Depends(get_db)):
    # Total whitelist vehicles
    total_whitelisted = db.query(Vehicle).count()
    active_whitelisted = db.query(Vehicle).filter(Vehicle.status == "ACTIVE").count()

    # Total events
    total_events = db.query(GateEvent).count()
    
    # Status breakdown
    authorized_count = db.query(GateEvent).filter(GateEvent.authorization_status == "AUTHORIZED").count()
    unknown_count = db.query(GateEvent).filter(GateEvent.authorization_status == "UNKNOWN").count()
    low_conf_count = db.query(GateEvent).filter(GateEvent.authorization_status == "LOW_CONFIDENCE").count()

    # Average confidence score
    avg_conf_row = db.query(func.avg(GateEvent.confidence_score)).scalar()
    avg_conf = round(float(avg_conf_row), 3) if avg_conf_row is not None else 0.0

    # Department breakdown from Whitelist
    dept_rows = db.query(Vehicle.department, func.count(Vehicle.id)).group_by(Vehicle.department).all()
    dept_distribution = [{"department": d[0], "count": d[1]} for d in dept_rows]

    # Vehicle type breakdown from Events
    veh_rows = db.query(GateEvent.vehicle_type, func.count(GateEvent.id)).group_by(GateEvent.vehicle_type).all()
    vehicle_types = [{"type": v[0], "count": v[1]} for v in veh_rows]

    auth_rate = round((authorized_count / total_events * 100), 1) if total_events > 0 else 0.0

    return {
        "summary": {
            "total_whitelisted": total_whitelisted,
            "active_whitelisted": active_whitelisted,
            "total_detections": total_events,
            "authorized_count": authorized_count,
            "unknown_alerts_count": unknown_count,
            "manual_reviews_count": low_conf_count,
            "avg_confidence": avg_conf,
            "auth_rate_percent": auth_rate
        },
        "department_distribution": dept_distribution,
        "vehicle_types": vehicle_types
    }
