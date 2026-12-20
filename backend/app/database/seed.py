from datetime import datetime, timedelta
from app.database.connection import SessionLocal, engine, Base
import logging
import secrets
from app.database.models import Vehicle, GateEvent, User

def ensure_admin_user():
    """Creates the first admin account if no user exists yet."""
    from app.config import ADMIN_USERNAME, ADMIN_PASSWORD
    from app.core.security import hash_password
    db = SessionLocal()
    try:
        if db.query(User).count() > 0:
            return
        password = ADMIN_PASSWORD or secrets.token_urlsafe(12)
        db.add(User(username=ADMIN_USERNAME, password_hash=hash_password(password), role="admin"))
        db.commit()
        log = logging.getLogger("anpr_app")
        if ADMIN_PASSWORD:
            log.info(f"Created admin account '{ADMIN_USERNAME}' with the password from ADMIN_PASSWORD.")
        else:
            banner = "=" * 64
            log.warning(
                f"\n{banner}\n No ADMIN_PASSWORD set. Created admin account:\n"
                f"   username: {ADMIN_USERNAME}\n   password: {password}\n"
                f" Log in and change it (or set ADMIN_PASSWORD in backend/.env before first start).\n{banner}"
            )
    finally:
        db.close()


def seed_database():
    Base.metadata.create_all(bind=engine)
    ensure_admin_user()
    
    # Auto-migrate event_source column if existing SQLite database doesn't have it
    with engine.connect() as conn:
        try:
            res = conn.execute(engine.raw_connection().cursor().execute if hasattr(conn, "cursor") else "PRAGMA table_info(gate_events)")
        except Exception:
            pass
        # Safer inspection via text
        from sqlalchemy import text
        try:
            cols = [row[1] for row in conn.execute(text("PRAGMA table_info(gate_events)")).fetchall()]
            if cols and "event_source" not in cols:
                conn.execute(text("ALTER TABLE gate_events ADD COLUMN event_source VARCHAR(32) DEFAULT 'LIVE_GATE_EVENT'"))
                conn.commit()
            # Ensure indexes exist
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_gate_events_normalized_plate ON gate_events (normalized_plate)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_gate_events_event_source ON gate_events (event_source)"))
            conn.commit()
        except Exception as e:
            print(f"Migration note: {e}")

    db = SessionLocal()
    try:
        # Check if vehicles already seeded
        if db.query(Vehicle).count() == 0:
            sample_vehicles = [
                Vehicle(
                    plate_number="MH12AB1234",
                    owner_name="Rajesh Sharma",
                    department="Resident - Flat A-204",
                    flat_unit="A-204",
                    tower_block="Tower Ashoka",
                    phone_number="+91 98230 11223",
                    vehicle_type="Car (Sedan)",
                    status="ACTIVE",
                    valid_until=datetime.utcnow() + timedelta(days=365)
                ),
                Vehicle(
                    plate_number="DL01C4321",
                    owner_name="Dr. Anita Desai",
                    department="Resident - Flat B-501",
                    flat_unit="B-501",
                    tower_block="Tower Bodhi",
                    phone_number="+91 98101 55443",
                    vehicle_type="SUV",
                    status="ACTIVE",
                    valid_until=datetime.utcnow() + timedelta(days=365)
                ),
                Vehicle(
                    plate_number="KA03MG4567",
                    owner_name="Vikramaditya Hegde",
                    department="Resident - Flat C-102",
                    flat_unit="C-102",
                    tower_block="Tower Chandra",
                    phone_number="+91 97412 88776",
                    vehicle_type="Car (Hatchback)",
                    status="ACTIVE",
                    valid_until=datetime.utcnow() + timedelta(days=365)
                ),
                Vehicle(
                    plate_number="22BH1234AA",
                    owner_name="Col. Sandeep Varma",
                    department="Resident - Flat A-PH1",
                    flat_unit="A-PH1",
                    tower_block="Tower Ashoka (Penthouse)",
                    phone_number="+91 94190 33221",
                    vehicle_type="SUV",
                    status="ACTIVE",
                    valid_until=datetime.utcnow() + timedelta(days=730)
                ),
                Vehicle(
                    plate_number="TN09BQ7788",
                    owner_name="Priya Ramakrishnan",
                    department="Resident - Flat D-303",
                    flat_unit="D-303",
                    tower_block="Tower Dhruva",
                    phone_number="+91 99401 22334",
                    vehicle_type="Car (Sedan)",
                    status="ACTIVE",
                    valid_until=datetime.utcnow() + timedelta(days=365)
                ),
                Vehicle(
                    plate_number="MH14DT9999",
                    owner_name="SwiftLog Logistics (Approved Vendor)",
                    department="Authorized Vendor / Supply",
                    flat_unit=None,
                    tower_block=None,
                    phone_number="+91 98811 00999",
                    vehicle_type="Truck",
                    status="ACTIVE",
                    valid_until=datetime.utcnow() + timedelta(days=90)
                ),
                Vehicle(
                    plate_number="MH02AK5678",
                    owner_name="Maintenance Staff (Gardening)",
                    department="Society Staff",
                    flat_unit=None,
                    tower_block=None,
                    phone_number="+91 93561 44200",
                    vehicle_type="Motorcycle",
                    status="ACTIVE",
                    valid_until=datetime.utcnow() + timedelta(days=365)
                ),
            ]
            db.add_all(sample_vehicles)
            db.commit()
            print("Successfully seeded initial authorized resident vehicles.")
        if db.query(GateEvent).count() == 0:
            now = datetime.utcnow()
            sample_events = [
                GateEvent(
                    gate_id="MAIN-GATE-ENTRY",
                    plate_number="MH 12 AB 1234",
                    normalized_plate="MH12AB1234",
                    confidence_score=0.94,
                    vehicle_type="Car (Sedan)",
                    authorization_status="AUTHORIZED",
                    gate_action="ALLOWED",
                    timestamp=now - timedelta(hours=3, minutes=15)
                ),
                GateEvent(
                    gate_id="MAIN-GATE-EXIT",
                    plate_number="MH 12 AB 1234",
                    normalized_plate="MH12AB1234",
                    confidence_score=0.91,
                    vehicle_type="Car (Sedan)",
                    authorization_status="AUTHORIZED",
                    gate_action="ALLOWED",
                    timestamp=now - timedelta(hours=7, minutes=40)
                ),
                GateEvent(
                    gate_id="MAIN-GATE-ENTRY",
                    plate_number="MH 12 AB 1234",
                    normalized_plate="MH12AB1234",
                    confidence_score=0.96,
                    vehicle_type="Car (Sedan)",
                    authorization_status="AUTHORIZED",
                    gate_action="ALLOWED",
                    timestamp=now - timedelta(days=1, hours=2, minutes=10)
                ),
                GateEvent(
                    gate_id="MAIN-GATE-ENTRY",
                    plate_number="22 BH 1234 AA",
                    normalized_plate="22BH1234AA",
                    confidence_score=0.89,
                    vehicle_type="SUV",
                    authorization_status="AUTHORIZED",
                    gate_action="ALLOWED",
                    timestamp=now - timedelta(hours=2, minutes=0)
                ),
                GateEvent(
                    gate_id="MAIN-GATE-ENTRY",
                    plate_number="UP16Z9876",
                    normalized_plate="UP16Z9876",
                    confidence_score=0.72,
                    vehicle_type="Car",
                    authorization_status="UNKNOWN",
                    gate_action="DENIED",
                    timestamp=now - timedelta(minutes=45)
                ),
            ]
            db.add_all(sample_events)
            db.commit()
            print("Successfully seeded initial community gate entry/exit logs.")
    finally:
        db.close()

if __name__ == "__main__":
    seed_database()
