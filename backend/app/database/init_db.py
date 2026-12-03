import os
import json
import secrets
from datetime import datetime, timezone
from sqlalchemy import inspect, text
from app.database.session import engine, SessionLocal, Base, ACTIVE_DIALECT
from app.models.models import (
    User, Customer, Vehicle, ValetStaff, ParkingZone, ParkingFloor, ParkingSlot,
    ValetTicket, VehicleImage, DamageReport, GpsTracking, SecurityAlert,
    RetrievalRequest, HandoverRecord, MessageDeliveryLog, PredictionResult,
    ActivityLog, Payment, OtpVerification, GpsDevice, SecuritySetting, ArchivedDemoBackup
)
from app.core.security import get_password_hash
from app.core.config import settings


def ensure_schema_migrations(target_engine):
    """
    Idempotently adds any missing columns defined in SQLAlchemy models,
    ensures required indexes/RLS on PostgreSQL, and backfills tokens without data loss.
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

    if dialect == "postgresql":
        with target_engine.begin() as conn:
            for tbl in ("vehicles", "valet_tickets", "retrieval_requests"):
                try:
                    conn.execute(text(f"ALTER TABLE {tbl} ALTER COLUMN customer_id DROP NOT NULL"))
                except Exception:
                    pass
            for widen in (
                "ALTER TABLE vehicle_images ALTER COLUMN file_path TYPE VARCHAR(500)",
                "ALTER TABLE handover_records ALTER COLUMN verified_code TYPE VARCHAR(60)",
            ):
                try:
                    conn.execute(text(widen))
                except Exception:
                    pass
            try:
                conn.execute(text("DROP INDEX IF EXISTS uq_single_super_admin_role"))
                conn.execute(text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_single_super_admin_role ON users (is_super_admin) WHERE is_super_admin = TRUE"
                ))
            except Exception:
                pass
            # Apply Supabase RLS baseline safely
            for table in Base.metadata.sorted_tables:
                try:
                    conn.execute(text(f"ALTER TABLE {table.name} ENABLE ROW LEVEL SECURITY"))
                except Exception:
                    pass


def _ensure_baseline_infrastructure(db):
    """Ensure ParkingFloors, ParkingZones, ParkingSlots, SecuritySettings, and GpsDevices exist."""
    default_floors = [
        ("Ground", 0, "Main Portico & Arrival Level"),
        ("Basement 1", -1, "Covered Sub-Level Parking Deck"),
        ("Basement 2", -2, "Extended Sub-Level Parking Deck"),
    ]
    floor_map = {}
    for name, order_num, desc in default_floors:
        fl = db.query(ParkingFloor).filter(ParkingFloor.name == name).first()
        if not fl:
            fl = ParkingFloor(name=name, floor_order=order_num, description=desc, is_active=True)
            db.add(fl)
            db.commit()
            db.refresh(fl)
        floor_map[name] = fl

    default_zones = [
        ("A", "Zone A • Main Portico", "Ground", "Primary standard check-in zone near hotel entrance"),
        ("B", "Zone B • Sub-Level Garage", "Basement 1", "Covered lower-level parking bay"),
        ("VIP", "VIP Executive Bay", "Ground", "Covered priority bay near lobby"),
        ("EV", "EV Charging Zone", "Ground", "Electric vehicle high-speed charging bays"),
    ]
    zone_map = {}
    for code, name, floor_name, desc in default_zones:
        z = db.query(ParkingZone).filter(ParkingZone.code == code).first()
        if not z:
            z = ParkingZone(code=code, name=name, floor_level=floor_name, description=desc, is_active=True)
            db.add(z)
            db.commit()
            db.refresh(z)
        zone_map[code] = z

    # Seed baseline parking slots ONLY if none exist yet
    if db.query(ParkingSlot).count() == 0:
        slots = []
        for i in range(1, 11):
            slots.append(ParkingSlot(
                slot_number=f"A-{100+i}", zone_id=zone_map["A"].id, floor_id=floor_map["Ground"].id,
                section="A", floor_level="Ground", slot_type="Standard", status="available",
                distance_meters=35.0 + (i * 2.5)
            ))
        for i in range(1, 11):
            slots.append(ParkingSlot(
                slot_number=f"B-{200+i}", zone_id=zone_map["B"].id, floor_id=floor_map["Basement 1"].id,
                section="B", floor_level="Basement 1", slot_type="Standard", status="available",
                distance_meters=85.0 + (i * 3.0)
            ))
        for i in range(1, 5):
            slots.append(ParkingSlot(
                slot_number=f"VIP-{i:02d}", zone_id=zone_map["VIP"].id, floor_id=floor_map["Ground"].id,
                section="VIP", floor_level="Ground", slot_type="VIP", status="available",
                distance_meters=15.0 + (i * 2.0)
            ))
        for i in range(1, 5):
            slots.append(ParkingSlot(
                slot_number=f"EV-{i:02d}", zone_id=zone_map["EV"].id, floor_id=floor_map["Ground"].id,
                section="EV", floor_level="Ground", slot_type="EV", status="available",
                distance_meters=25.0 + (i * 2.5)
            ))
        db.add_all(slots)
        db.commit()

    # Backfill zone_id and floor_id on existing slots
    for s in db.query(ParkingSlot).all():
        changed = False
        if not s.zone_id and s.section in zone_map:
            s.zone_id = zone_map[s.section].id
            changed = True
        if not s.floor_id:
            fl = floor_map.get(s.floor_level)
            if not fl and s.floor_level:
                fl = ParkingFloor(name=s.floor_level, floor_order=1, is_active=True)
                db.add(fl)
                db.commit()
                db.refresh(fl)
                floor_map[s.floor_level] = fl
            if fl:
                s.floor_id = fl.id
                changed = True
        if changed:
            db.add(s)
    db.commit()

    # Backfill public_access_token & billing defaults on existing tickets
    for t in db.query(ValetTicket).all():
        changed = False
        if not t.public_access_token:
            t.public_access_token = secrets.token_urlsafe(24)
            changed = True
        if t.base_fee is None:
            t.base_fee = float(t.fee or settings.VALET_BASE_FEE_INR)
            changed = True
        if t.tax_amount is None:
            t.tax_amount = 0.0
            changed = True
        if changed:
            db.add(t)
    db.commit()

    # Ensure single SecuritySetting record
    if db.query(SecuritySetting).count() == 0:
        db.add(SecuritySetting(
            geofence_center_lat=settings.GEOFENCE_CENTER_LAT,
            geofence_center_lng=settings.GEOFENCE_CENTER_LNG,
            geofence_radius_meters=settings.GEOFENCE_RADIUS_METERS,
            speed_limit_kmh=settings.SPEED_LIMIT_KMH,
            parked_drift_threshold_meters=settings.PARKED_DRIFT_THRESHOLD_METERS,
            max_excursion_meters=settings.MAX_EXCURSION_METERS,
            gps_disconnect_timeout_seconds=settings.GPS_DISCONNECT_TIMEOUT_SECONDS,
        ))
        db.commit()

    # Ensure dedicated GPS hardware device pool in DB
    if db.query(GpsDevice).count() == 0:
        devices = [
            GpsDevice(device_id="GPS-DEVICE-01", device_name="Pixel-Tracker-01", status="available"),
            GpsDevice(device_id="GPS-DEVICE-02", device_name="Pixel-Tracker-02", status="available"),
            GpsDevice(device_id="GPS-DEVICE-03", device_name="Galaxy-Tracker-03", status="available"),
            GpsDevice(device_id="GPS-DEVICE-04", device_name="Galaxy-Tracker-04", status="available"),
            GpsDevice(device_id="GPS-DEVICE-05", device_name="OnePlus-Tracker-05", status="available"),
        ]
        db.add_all(devices)
        db.commit()


def _serialize_rows(rows) -> list:
    out = []
    for r in rows:
        d = {}
        for col in r.__table__.columns:
            val = getattr(r, col.name)
            if isinstance(val, datetime):
                val = val.isoformat()
            d[col.name] = val
        out.append(d)
    return out


def cleanup_demo_data(db, force: bool = False) -> dict:
    """
    Safely inspects dependencies, archives matched demo/stale test records into
    archived_demo_backups, removes them without deleting real check-ins or active config,
    and reconciles parking slot occupancy + staff retrieval counters.
    """
    marker_action = "DEMO_DATA_CLEANED_V3"
    if not force and db.query(ActivityLog).filter(ActivityLog.action == marker_action).first():
        return {"skipped": True, "reason": "Already cleaned."}

    backup_tag = f"demo_cleanup_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    summary = {
        "backup_tag": backup_tag,
        "deleted_tickets": 0,
        "deleted_vehicles": 0,
        "deleted_customers": 0,
        "deleted_zones": 0,
        "deleted_alerts": 0,
        "released_slots": 0,
    }

    # 1. Identify seeded demo tickets (TKT-VALET-2026*) and orphan unassigned 'requested' tickets with 0 images
    seeded_tickets = db.query(ValetTicket).filter(ValetTicket.ticket_uuid.like("TKT-VALET-2026%")).all()
    orphan_requested = (
        db.query(ValetTicket)
        .filter(
            ValetTicket.status == "requested",
            ValetTicket.slot_id == None,
        )
        .all()
    )
    orphan_requested = [t for t in orphan_requested if len(t.images or []) == 0]

    target_tickets_map = {t.id: t for t in (seeded_tickets + orphan_requested)}
    target_ticket_ids = list(target_tickets_map.keys())
    target_tickets = list(target_tickets_map.values())

    if target_tickets:
        db.add(ArchivedDemoBackup(
            backup_tag=backup_tag,
            table_name="valet_tickets",
            record_count=len(target_tickets),
            payload_json=json.dumps(_serialize_rows(target_tickets)),
        ))

    # Delete alerts tied to demo tickets OR simulated alerts
    from sqlalchemy import or_
    alert_filters = [SecurityAlert.title.ilike("%Speed Anomaly on Approach Ramp%")]
    if target_ticket_ids:
        alert_filters.append(SecurityAlert.ticket_id.in_(target_ticket_ids))
    demo_alerts = db.query(SecurityAlert).filter(or_(*alert_filters)).all()
    if demo_alerts:
        db.add(ArchivedDemoBackup(
            backup_tag=backup_tag,
            table_name="security_alerts",
            record_count=len(demo_alerts),
            payload_json=json.dumps(_serialize_rows(demo_alerts)),
        ))
        for al in demo_alerts:
            db.delete(al)
        summary["deleted_alerts"] = len(demo_alerts)

    # Delete targeted demo/orphan tickets (cascades retrieval_requests, handovers, gps, logs)
    for t in target_tickets:
        if t.parking_slot and t.parking_slot.status == "occupied":
            t.parking_slot.status = "available"
            summary["released_slots"] += 1
        db.delete(t)
    summary["deleted_tickets"] = len(target_tickets)
    db.commit()

    # 2. Remove unused demo vehicles (CA-4EVA99, NY-Q78891, DL8CA5678, MH12DE9090, or UP16AX1234 if zero remaining tickets)
    demo_plates = ["CA-4EVA99", "NY-Q78891", "DL8CA5678", "MH12DE9090", "UP16AX1234"]
    demo_vehicles = db.query(Vehicle).filter(Vehicle.license_plate.in_(demo_plates)).all()
    removable_vehicles = [v for v in demo_vehicles if db.query(ValetTicket).filter(ValetTicket.vehicle_id == v.id).count() == 0]
    if removable_vehicles:
        db.add(ArchivedDemoBackup(
            backup_tag=backup_tag,
            table_name="vehicles",
            record_count=len(removable_vehicles),
            payload_json=json.dumps(_serialize_rows(removable_vehicles)),
        ))
        for v in removable_vehicles:
            db.delete(v)
        summary["deleted_vehicles"] = len(removable_vehicles)
        db.commit()

    # 3. Remove demo customers without any remaining real tickets
    demo_custs = (
        db.query(Customer)
        .filter(Customer.full_name.in_(["Johnathan Hayes", "Sarah Jenkins", "Smriti Saxena"]))
        .all()
    )
    removable_custs = [
        c for c in demo_custs
        if db.query(ValetTicket).filter(ValetTicket.walkin_customer_id == c.id).count() == 0
        and db.query(Vehicle).filter(Vehicle.owner_customer_id == c.id).count() == 0
    ]
    if removable_custs:
        db.add(ArchivedDemoBackup(
            backup_tag=backup_tag,
            table_name="customers",
            record_count=len(removable_custs),
            payload_json=json.dumps(_serialize_rows(removable_custs)),
        ))
        for c in removable_custs:
            db.delete(c)
        summary["deleted_customers"] = len(removable_custs)
        db.commit()

    # 4. Remove empty test zone VIP2 if it has zero occupied/active slots
    vip2_zone = db.query(ParkingZone).filter(ParkingZone.code == "VIP2").first()
    if vip2_zone:
        vip2_slots = db.query(ParkingSlot).filter(ParkingSlot.zone_id == vip2_zone.id).all()
        if all(s.status != "occupied" for s in vip2_slots):
            db.add(ArchivedDemoBackup(
                backup_tag=backup_tag,
                table_name="parking_zones",
                record_count=1,
                payload_json=json.dumps(_serialize_rows([vip2_zone])),
            ))
            for s in vip2_slots:
                db.delete(s)
            db.delete(vip2_zone)
            summary["deleted_zones"] = 1
            db.commit()

    # 5. Remove seeded demo users (admin@valetai.com, staff@valetai.com, staff2@valetai.com) cleanly
    from sqlalchemy import func as sa_func
    demo_emails = ["admin@valetai.com", "staff@valetai.com", "staff2@valetai.com"]
    demo_users = db.query(User).filter(sa_func.lower(User.email).in_(demo_emails)).all()
    if demo_users:
        db.add(ArchivedDemoBackup(
            backup_tag=backup_tag,
            table_name="users_demo",
            record_count=len(demo_users),
            payload_json=json.dumps(_serialize_rows(demo_users)),
        ))
        for du in demo_users:
            sp = db.query(ValetStaff).filter(ValetStaff.user_id == du.id).first()
            if sp:
                for t in db.query(ValetTicket).filter(ValetTicket.staff_id == sp.id).all():
                    t.staff_id = None
                for rr in db.query(RetrievalRequest).filter(RetrievalRequest.assigned_staff_id == sp.id).all():
                    rr.assigned_staff_id = None
                for hr in db.query(HandoverRecord).filter(HandoverRecord.staff_id == sp.id).all():
                    hr.staff_id = None
                db.delete(sp)
            for v in db.query(Vehicle).filter(Vehicle.customer_id == du.id).all():
                v.customer_id = None
            for t in db.query(ValetTicket).filter(ValetTicket.customer_id == du.id).all():
                t.customer_id = None
            for hr in db.query(HandoverRecord).filter(HandoverRecord.verified_by_user_id == du.id).all():
                hr.verified_by_user_id = None
            for al in db.query(ActivityLog).filter(ActivityLog.user_id == du.id).all():
                al.user_id = None
            db.delete(du)
        db.commit()

    # 6. Reconcile slot occupied statuses against actual open tickets & reset fake staff retrieval counts
    active_slot_ids = {
        row[0]
        for row in db.query(ValetTicket.slot_id)
        .filter(
            ValetTicket.slot_id != None,
            ValetTicket.status.in_(["checked_in", "parked", "retrieval_requested", "in_retrieval", "ready_for_pickup"]),
        )
        .all()
    }
    for s in db.query(ParkingSlot).all():
        if s.status == "occupied" and s.id not in active_slot_ids:
            s.status = "available"
            summary["released_slots"] += 1

    for sp in db.query(ValetStaff).all():
        real_count = db.query(HandoverRecord).filter(HandoverRecord.staff_id == sp.id).count()
        sp.total_retrievals = real_count

    db.add(ActivityLog(
        action="DEMO_DATA_CLEANED_V3",
        activity_type="SYSTEM_CLEANUP",
        entity_type="system",
        details=f"Cleaned demo data cleanly ({json.dumps(summary)})",
        created_at=datetime.now(timezone.utc),
    ))
    db.commit()
    return summary


def init_db():
    print(f"[*] Initializing database tables using engine dialect: {ACTIVE_DIALECT.upper()}...")
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)
    print("[+] All platform tables created/migrated successfully!")

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.INSPECTION_DIR, exist_ok=True)

    db = SessionLocal()
    try:
        from sqlalchemy import func as sa_func
        # 1. Enforce ONLY ONE authorized Super Admin: Smriti Saxena (smritisaxena2007@gmail.com)
        super_email = settings.SUPER_ADMIN_EMAIL.strip().lower()
        for other_sa in db.query(User).filter(
            sa_func.lower(User.email) != super_email,
            (User.is_super_admin == True) | (User.role.in_(["admin", "super_admin"]))
        ).all():
            other_sa.is_super_admin = False
            if other_sa.role in ("admin", "super_admin"):
                other_sa.role = "valet_staff"
        db.commit()

        super_user = db.query(User).filter(sa_func.lower(User.email) == super_email).first()
        if not super_user:
            admin_pw = os.getenv("SUPER_ADMIN_PASSWORD", "@password_02")
            super_user = User(
                email=super_email,
                hashed_password=get_password_hash(admin_pw),
                full_name=settings.SUPER_ADMIN_NAME,
                phone=settings.VALET_SUPPORT_PHONE,
                role="super_admin",
                is_super_admin=True,
                account_status="active",
                is_active=True,
            )
            db.add(super_user)
            db.commit()
            db.refresh(super_user)
        else:
            super_user.full_name = settings.SUPER_ADMIN_NAME
            super_user.role = "super_admin"
            super_user.is_super_admin = True
            super_user.account_status = "active"
            super_user.is_active = True
            db.commit()

        # Ensure Super Admin does not carry a valet_staff employee card
        stale_sa_staff = db.query(ValetStaff).filter(ValetStaff.user_id == super_user.id).first()
        if stale_sa_staff:
            db.delete(stale_sa_staff)
            db.commit()

        # Sync account_status on existing non-admin users & staff profiles cleanly
        for u in db.query(User).filter(User.id != super_user.id).all():
            if not u.account_status:
                u.account_status = "active" if u.is_active else "deactivated"
            if u.role == "customer":
                # Keep customer rows out of operations cleanly unless converted
                pass
            sp = db.query(ValetStaff).filter(ValetStaff.user_id == u.id).first()
            if sp and not sp.account_status:
                sp.account_status = u.account_status
        db.commit()

        _ensure_baseline_infrastructure(db)
        cleanup_res = cleanup_demo_data(db, force=False)
        print(f"[*] Production DB verified. Super Admin: {super_email} | Cleanup status: {cleanup_res}")

    except Exception as e:
        db.rollback()
        print(f"[!] Error initializing database: {e}")
        raise e
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
