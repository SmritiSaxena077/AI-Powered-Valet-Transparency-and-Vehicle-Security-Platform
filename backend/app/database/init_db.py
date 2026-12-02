import os
import json
from datetime import datetime, timedelta
from sqlalchemy import inspect, text
from app.database.session import engine, SessionLocal, Base, ACTIVE_DIALECT
from app.models.models import (
    User, Customer, Vehicle, ValetStaff, ParkingZone, ParkingSlot, ValetTicket,
    VehicleImage, DamageReport, GpsTracking, SecurityAlert,
    RetrievalRequest, HandoverRecord, MessageDeliveryLog, PredictionResult, ActivityLog
)
from app.core.security import get_password_hash
from app.core.config import settings


def ensure_schema_migrations(target_engine):
    """
    Idempotently adds any missing columns defined in SQLAlchemy models
    and relaxes legacy NOT NULL constraints on PostgreSQL without losing existing data.
    """
    inspector = inspect(target_engine)
    dialect = ACTIVE_DIALECT.lower()

    def _sql_type(col) -> str:
        t_str = str(col.type)
        if dialect == "sqlite":
            if "BOOLEAN" in t_str.upper():
                return "BOOLEAN"
            if "DATETIME" in t_str.upper() or "TIMESTAMP" in t_str.upper():
                return "TIMESTAMP"
            return t_str
        if "DATETIME" in t_str.upper():
            return "TIMESTAMP"
        return t_str

    for table in Base.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        existing_cols = {c["name"] for c in inspector.get_columns(table.name)}
        for col in table.columns:
            if col.name not in existing_cols:
                col_sql = _sql_type(col)
                with target_engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col_sql}"))
                    print(f"[MIGRATION] Added {table.name}.{col.name} ({col_sql})")

    # On PostgreSQL, relax legacy NOT NULL constraints on customer_id so walk-in customers work cleanly
    if dialect == "postgresql":
        with target_engine.begin() as conn:
            for tbl in ("vehicles", "valet_tickets", "retrieval_requests"):
                try:
                    conn.execute(text(f"ALTER TABLE {tbl} ALTER COLUMN customer_id DROP NOT NULL"))
                except Exception:
                    pass


def _ensure_zones_and_backfill(db):
    """Ensure ParkingZone records exist and backfill walk-in fields on existing records."""
    default_zones = [
        ("A", "Zone A • Main Portico", "Ground", "Primary standard check-in zone near hotel entrance"),
        ("B", "Zone B • Sub-Level Garage", "Basement 1", "Covered lower-level parking bay"),
        ("VIP", "VIP Executive Bay", "Ground", "Covered priority bay near lobby"),
        ("EV", "EV Charging Zone", "Ground", "Electric vehicle high-speed charging bays"),
    ]
    zone_map = {}
    for code, name, floor, desc in default_zones:
        z = db.query(ParkingZone).filter(ParkingZone.code == code).first()
        if not z:
            z = ParkingZone(code=code, name=name, floor_level=floor, description=desc, is_active=True)
            db.add(z)
            db.commit()
            db.refresh(z)
        zone_map[code] = z

    # Backfill slot zone_id
    slots_without_zone = db.query(ParkingSlot).filter(ParkingSlot.zone_id == None).all()
    for s in slots_without_zone:
        z = zone_map.get(s.section)
        if z:
            s.zone_id = z.id

    # Backfill customer_name & customer_phone on vehicles and tickets
    for v in db.query(Vehicle).all():
        if not v.customer_name and v.customer:
            v.customer_name = v.customer.full_name
            v.customer_phone = v.customer.phone or "+1 (555) 010-0000"
        if v.customer_name and not v.owner_customer_id:
            cust = db.query(Customer).filter(Customer.phone == (v.customer_phone or "")).first()
            if not cust:
                cust = Customer(
                    full_name=v.customer_name,
                    phone=v.customer_phone or "+1 (555) 010-0000",
                    email=v.customer.email if v.customer else None,
                    user_id=v.customer_id,
                )
                db.add(cust)
                db.commit()
                db.refresh(cust)
            v.owner_customer_id = cust.id

    for t in db.query(ValetTicket).all():
        if not t.customer_name:
            if t.vehicle and t.vehicle.customer_name:
                t.customer_name = t.vehicle.customer_name
                t.customer_phone = t.vehicle.customer_phone
                t.walkin_customer_id = t.vehicle.owner_customer_id
            elif t.customer:
                t.customer_name = t.customer.full_name
                t.customer_phone = t.customer.phone or "+1 (555) 010-0000"
        if t.status == "completed" and not t.handover_record:
            checkin_t = t.check_in_time or t.created_at or datetime.utcnow()
            checkout_t = t.check_out_time or datetime.utcnow()
            duration_mins = round(max(1.0, (checkout_t - checkin_t).total_seconds() / 60.0), 1)
            db.add(HandoverRecord(
                ticket_id=t.id,
                vehicle_id=t.vehicle_id,
                customer_name=t.customer_name or "Walk-in Guest",
                customer_phone=t.customer_phone,
                staff_id=t.staff_id,
                verified_by_user_id=None,
                verification_method="pin",
                verified_code=t.pin_code,
                released_slot_number=t.parking_slot.slot_number if t.parking_slot else "A-101",
                checkin_time=checkin_t,
                handover_time=checkout_t,
                total_duration_minutes=duration_mins,
                notes="Completed valet handover record.",
            ))

    db.commit()


def init_db():
    print(f"[*] Initializing database tables using engine dialect: {ACTIVE_DIALECT.upper()}...")
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)
    print("[+] All platform tables created/migrated successfully!")

    # Ensure static directories exist
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.INSPECTION_DIR, exist_ok=True)

    db = SessionLocal()
    try:
        admin_check = db.query(User).filter(User.email == "admin@valetai.com").first()
        if admin_check:
            _ensure_zones_and_backfill(db)
            print("[*] Database already seeded; verified zones and schema backfill.")
            return

        print("[*] Seeding initial demonstration data...")

        # 1. Users (Staff & Management; legacy customer accounts retained for existing DB FK compatibility)
        admin_user = User(
            email="admin@valetai.com",
            hashed_password=get_password_hash("admin123"),
            full_name="Alexander Vance (Chief Manager)",
            phone="+1 (555) 019-2831",
            role="admin",
            is_active=True
        )
        staff_user1 = User(
            email="staff@valetai.com",
            hashed_password=get_password_hash("staff123"),
            full_name="Marcus Rivera (Lead Valet)",
            phone="+1 (555) 012-9844",
            role="valet_staff",
            is_active=True
        )
        staff_user2 = User(
            email="staff2@valetai.com",
            hashed_password=get_password_hash("staff123"),
            full_name="David Chen (Valet Associate)",
            phone="+1 (555) 014-7732",
            role="valet_staff",
            is_active=True
        )
        db.add_all([admin_user, staff_user1, staff_user2])
        db.commit()

        # Walk-in Customers (no app login required)
        cust1 = Customer(full_name="Johnathan Hayes", phone="+919876543210", email="john@example.com")
        cust2 = Customer(full_name="Sarah Jenkins", phone="+919811223344", email="sarah@example.com")
        db.add_all([cust1, cust2])
        db.commit()

        # 2. Staff Profiles
        staff_profile1 = ValetStaff(
            user_id=staff_user1.id,
            employee_code="VALET-001",
            phone_number=staff_user1.phone,
            shift_status="active",
            total_retrievals=142,
            rating=4.95
        )
        staff_profile2 = ValetStaff(
            user_id=staff_user2.id,
            employee_code="VALET-002",
            phone_number=staff_user2.phone,
            shift_status="active",
            total_retrievals=98,
            rating=4.88
        )
        db.add_all([staff_profile1, staff_profile2])
        db.commit()

        # 3. Zones & Parking Slots
        z_a = ParkingZone(code="A", name="Zone A • Main Portico", floor_level="Ground")
        z_b = ParkingZone(code="B", name="Zone B • Sub-Level Garage", floor_level="Basement 1")
        z_vip = ParkingZone(code="VIP", name="VIP Executive Bay", floor_level="Ground")
        z_ev = ParkingZone(code="EV", name="EV Charging Zone", floor_level="Ground")
        db.add_all([z_a, z_b, z_vip, z_ev])
        db.commit()

        slots = []
        for i in range(1, 11):
            slots.append(ParkingSlot(
                slot_number=f"A-{100+i}", zone_id=z_a.id, section="A",
                floor_level="Ground", slot_type="Standard", status="available",
                distance_meters=35.0 + (i * 2.5)
            ))
        for i in range(1, 11):
            slots.append(ParkingSlot(
                slot_number=f"B-{200+i}", zone_id=z_b.id, section="B",
                floor_level="Basement 1", slot_type="Standard", status="available",
                distance_meters=85.0 + (i * 3.0)
            ))
        for i in range(1, 5):
            slots.append(ParkingSlot(
                slot_number=f"VIP-{i:02d}", zone_id=z_vip.id, section="VIP",
                floor_level="Ground", slot_type="VIP", status="available",
                distance_meters=15.0 + (i * 2.0)
            ))
        for i in range(1, 5):
            slots.append(ParkingSlot(
                slot_number=f"EV-{i:02d}", zone_id=z_ev.id, section="EV",
                floor_level="Ground", slot_type="EV", status="available",
                distance_meters=25.0 + (i * 2.5)
            ))
        db.add_all(slots)
        db.commit()

        # 4. Vehicles
        v1 = Vehicle(
            owner_customer_id=cust1.id, customer_name=cust1.full_name, customer_phone=cust1.phone,
            license_plate="UP16AX1234", make="BMW", model="3 Series M340i", year=2023,
            color="Portimao Blue", vehicle_type="Luxury", notes="Covered VIP bay preferred."
        )
        v2 = Vehicle(
            owner_customer_id=cust1.id, customer_name=cust1.full_name, customer_phone=cust1.phone,
            license_plate="DL8CA5678", make="Audi", model="A4 Technology", year=2024,
            color="Glacier White", vehicle_type="Sedan", notes="Handle carefully."
        )
        v3 = Vehicle(
            owner_customer_id=cust2.id, customer_name=cust2.full_name, customer_phone=cust2.phone,
            license_plate="MH12DE9090", make="Mercedes-Benz", model="C300 AMG", year=2023,
            color="Obsidian Black", vehicle_type="Luxury", notes="Smooth handover verified."
        )
        db.add_all([v1, v2, v3])
        db.commit()

        # 5. Tickets
        slot_vip1 = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "VIP-01").first()
        slot_vip1.status = "occupied"
        t1_uuid = "TKT-VALET-202601"
        t1 = ValetTicket(
            ticket_uuid=t1_uuid, walkin_customer_id=cust1.id,
            customer_name=cust1.full_name, customer_phone=cust1.phone,
            vehicle_id=v1.id, staff_id=staff_profile1.id, slot_id=slot_vip1.id,
            status="parked",
            check_in_time=datetime.utcnow() - timedelta(hours=2, minutes=15),
            parked_time=datetime.utcnow() - timedelta(hours=2, minutes=5),
            qr_code_token=f"QR-{t1_uuid}", pin_code="8492",
            estimated_wait_time_mins=5.0, fee=30.0, payment_status="unpaid",
            notes="Checked in with camera inspection."
        )

        slot_a1 = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "A-101").first()
        slot_a1.status = "occupied"
        t2_uuid = "TKT-VALET-202602"
        t2 = ValetTicket(
            ticket_uuid=t2_uuid, walkin_customer_id=cust1.id,
            customer_name=cust1.full_name, customer_phone=cust1.phone,
            vehicle_id=v2.id, staff_id=staff_profile2.id, slot_id=slot_a1.id,
            status="retrieval_requested",
            check_in_time=datetime.utcnow() - timedelta(hours=3, minutes=30),
            parked_time=datetime.utcnow() - timedelta(hours=3, minutes=20),
            retrieval_requested_time=datetime.utcnow() - timedelta(minutes=5),
            qr_code_token=f"QR-{t2_uuid}", pin_code="3921",
            estimated_wait_time_mins=4.5, fee=25.0, payment_status="unpaid",
            notes="Customer requested car via web ticket link."
        )

        t3_uuid = "TKT-VALET-202603"
        t3_in = datetime.utcnow() - timedelta(days=1, hours=4)
        t3_out = datetime.utcnow() - timedelta(days=1, minutes=48)
        t3 = ValetTicket(
            ticket_uuid=t3_uuid, walkin_customer_id=cust2.id,
            customer_name=cust2.full_name, customer_phone=cust2.phone,
            vehicle_id=v3.id, staff_id=staff_profile1.id, slot_id=None,
            status="completed",
            check_in_time=t3_in,
            parked_time=datetime.utcnow() - timedelta(days=1, hours=3, minutes=50),
            retrieval_requested_time=datetime.utcnow() - timedelta(days=1, hours=1),
            check_out_time=t3_out,
            qr_code_token=f"QR-{t3_uuid}", pin_code="1144",
            estimated_wait_time_mins=6.0, fee=40.0, payment_status="paid",
            notes="Handed over cleanly after PIN verification."
        )
        db.add_all([t1, t2, t3])
        db.commit()

        # 6. Handover record for completed ticket
        db.add(HandoverRecord(
            ticket_id=t3.id, vehicle_id=v3.id,
            customer_name=cust2.full_name, customer_phone=cust2.phone,
            staff_id=staff_profile1.id, verified_by_user_id=staff_user1.id,
            verification_method="pin", verified_code="1144",
            released_slot_number="A-102",
            checkin_time=t3_in, handover_time=t3_out, total_duration_minutes=192.0,
            notes="Verified customer PIN before handover."
        ))

        # 7. Seed Retrieval Request for Ticket 2
        db.add(RetrievalRequest(
            ticket_id=t2.id, requester_phone=cust1.phone,
            assigned_staff_id=staff_profile2.id,
            requested_at=datetime.utcnow() - timedelta(minutes=5),
            estimated_retrieval_mins=4.5, priority_score=1.8, priority_level="High",
            status="queued", customer_notes="At main portico waiting for pickup."
        ))

        # 8. Seed GPS & Security Alert
        base_lat = settings.GEOFENCE_CENTER_LAT
        base_lng = settings.GEOFENCE_CENTER_LNG
        db.add_all([
            GpsTracking(
                ticket_id=t1.id, vehicle_id=v1.id,
                latitude=base_lat + 0.0003, longitude=base_lng + 0.0002,
                speed_kmh=12.4, heading=45.0, is_in_geofence=True, is_simulated=True,
                recorded_at=datetime.utcnow() - timedelta(minutes=12)
            ),
            GpsTracking(
                ticket_id=t1.id, vehicle_id=v1.id,
                latitude=base_lat + 0.0005, longitude=base_lng + 0.0004,
                speed_kmh=0.0, heading=0.0, is_in_geofence=True, is_simulated=True,
                recorded_at=datetime.utcnow() - timedelta(minutes=2)
            ),
            SecurityAlert(
                ticket_id=t1.id, vehicle_id=v1.id,
                alert_type="speed_violation", severity="medium",
                title="Speed Anomaly on Approach Ramp",
                description="Vehicle briefly hit 38.5 km/h inside facility.",
                status="resolved", resolved_by="Alexander Vance",
                resolved_at=datetime.utcnow() - timedelta(hours=1),
                created_at=datetime.utcnow() - timedelta(hours=2)
            )
        ])

        db.commit()
        print("[+] Demonstration database seeding completed successfully!")

    except Exception as e:
        db.rollback()
        print(f"[!] Error seeding database: {e}")
        raise e
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
