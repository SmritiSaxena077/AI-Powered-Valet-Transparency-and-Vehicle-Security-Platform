import os
import uuid
import json
from datetime import datetime, timedelta
from app.database.session import engine, SessionLocal, Base, ACTIVE_DIALECT
from app.models.models import (
    User, Vehicle, ValetStaff, ParkingSlot, ValetTicket,
    VehicleImage, DamageReport, GpsTracking, SecurityAlert,
    RetrievalRequest, PredictionResult, ActivityLog
)
from app.core.security import get_password_hash
from app.core.config import settings

def init_db():
    print(f"[*] Initializing database tables using engine dialect: {ACTIVE_DIALECT.upper()}...")
    Base.metadata.create_all(bind=engine)
    print("[+] All 12 tables created or verified successfully!")

    # Ensure static directories exist
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.INSPECTION_DIR, exist_ok=True)

    db = SessionLocal()
    try:
        # Check if already seeded
        admin_check = db.query(User).filter(User.email == "admin@valetai.com").first()
        if admin_check:
            print("[*] Database is already seeded with initial data. Skipping seed.")
            return

        print("[*] Seeding initial demonstration data...")

        # 1. Users
        admin_user = User(
            email="admin@valetai.com",
            hashed_password=get_password_hash("admin123"),
            full_name="Alexander Vance (Chief Admin)",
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
        customer1 = User(
            email="john@example.com",
            hashed_password=get_password_hash("customer123"),
            full_name="Johnathan Hayes",
            phone="+1 (555) 018-4422",
            role="customer",
            is_active=True
        )
        customer2 = User(
            email="sarah@example.com",
            hashed_password=get_password_hash("customer123"),
            full_name="Sarah Jenkins",
            phone="+1 (555) 017-9911",
            role="customer",
            is_active=True
        )

        db.add_all([admin_user, staff_user1, staff_user2, customer1, customer2])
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

        # 3. Parking Slots
        slots = []
        # Ground Floor Zone A
        for i in range(1, 11):
            slots.append(ParkingSlot(
                slot_number=f"A-{100+i}",
                section="A",
                floor_level="Ground",
                slot_type="Standard",
                status="available",
                distance_meters=35.0 + (i * 2.5)
            ))
        # Basement 1 Zone B
        for i in range(1, 11):
            slots.append(ParkingSlot(
                slot_number=f"B-{200+i}",
                section="B",
                floor_level="Basement 1",
                slot_type="Standard",
                status="available",
                distance_meters=85.0 + (i * 3.0)
            ))
        # VIP Slots
        for i in range(1, 5):
            slots.append(ParkingSlot(
                slot_number=f"VIP-{i:02d}",
                section="VIP",
                floor_level="Ground",
                slot_type="VIP",
                status="available",
                distance_meters=15.0 + (i * 2.0)
            ))
        # EV Charging Slots
        for i in range(1, 5):
            slots.append(ParkingSlot(
                slot_number=f"EV-{i:02d}",
                section="EV",
                floor_level="Ground",
                slot_type="EV",
                status="available",
                distance_meters=25.0 + (i * 2.5)
            ))
        db.add_all(slots)
        db.commit()

        # 4. Vehicles
        v1 = Vehicle(
            customer_id=customer1.id,
            license_plate="CA-9XJ821",
            make="BMW",
            model="M340i xDrive",
            year=2023,
            color="Portimao Blue",
            vehicle_type="Luxury",
            notes="Please park in covered VIP slot away from pillars."
        )
        v2 = Vehicle(
            customer_id=customer1.id,
            license_plate="CA-4EVA99",
            make="Tesla",
            model="Model Y Long Range",
            year=2024,
            color="Pearl White",
            vehicle_type="Electric",
            notes="Charge vehicle if battery is below 40%."
        )
        v3 = Vehicle(
            customer_id=customer2.id,
            license_plate="NY-Q78891",
            make="Audi",
            model="Q7 Prestige",
            year=2022,
            color="Mythos Black",
            vehicle_type="SUV",
            notes="Child car seat installed in back right."
        )
        v4 = Vehicle(
            customer_id=customer2.id,
            license_plate="CA-7KPL02",
            make="Porsche",
            model="Taycan 4S",
            year=2023,
            color="Frozen Blue",
            vehicle_type="Luxury",
            notes="Handle with extra care. Ceramic coated."
        )
        db.add_all([v1, v2, v3, v4])
        db.commit()

        # 5. Tickets in various realistic stages
        # Ticket 1: Currently Parked (BMW M340i)
        slot_a1 = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "VIP-01").first()
        slot_a1.status = "occupied"
        
        t1_uuid = "TKT-VALET-202601"
        t1 = ValetTicket(
            ticket_uuid=t1_uuid,
            customer_id=customer1.id,
            vehicle_id=v1.id,
            staff_id=staff_profile1.id,
            slot_id=slot_a1.id,
            status="parked",
            check_in_time=datetime.utcnow() - timedelta(hours=2, minutes=15),
            parked_time=datetime.utcnow() - timedelta(hours=2, minutes=5),
            qr_code_token=f"QR-{t1_uuid}",
            pin_code="8492",
            estimated_wait_time_mins=6.0,
            fee=30.0,
            payment_status="paid",
            notes="VIP Customer - Checked in with full 4-angle visual inspection"
        )

        # Ticket 2: Retrieval Requested (Tesla Model Y)
        slot_ev1 = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "EV-01").first()
        slot_ev1.status = "occupied"
        t2_uuid = "TKT-VALET-202602"
        t2 = ValetTicket(
            ticket_uuid=t2_uuid,
            customer_id=customer1.id,
            vehicle_id=v2.id,
            staff_id=staff_profile2.id,
            slot_id=slot_ev1.id,
            status="retrieval_requested",
            check_in_time=datetime.utcnow() - timedelta(hours=3, minutes=30),
            parked_time=datetime.utcnow() - timedelta(hours=3, minutes=20),
            retrieval_requested_time=datetime.utcnow() - timedelta(minutes=7),
            qr_code_token=f"QR-{t2_uuid}",
            pin_code="3921",
            estimated_wait_time_mins=4.5,
            fee=25.0,
            payment_status="paid",
            notes="Retrieval priority requested through customer dashboard."
        )

        # Ticket 3: Completed Yesterday (Audi Q7)
        t3_uuid = "TKT-VALET-202603"
        t3 = ValetTicket(
            ticket_uuid=t3_uuid,
            customer_id=customer2.id,
            vehicle_id=v3.id,
            staff_id=staff_profile1.id,
            slot_id=None,
            status="completed",
            check_in_time=datetime.utcnow() - timedelta(days=1, hours=4),
            parked_time=datetime.utcnow() - timedelta(days=1, hours=3, minutes=50),
            retrieval_requested_time=datetime.utcnow() - timedelta(days=1, hours=1),
            check_out_time=datetime.utcnow() - timedelta(days=1, minutes=48),
            qr_code_token=f"QR-{t3_uuid}",
            pin_code="1144",
            estimated_wait_time_mins=7.0,
            fee=25.0,
            payment_status="paid",
            notes="Smooth retrieval, zero new damages verified at checkout."
        )

        db.add_all([t1, t2, t3])
        db.commit()

        # 6. Seed Inspection and Damage Reports for Ticket 1
        d1 = DamageReport(
            ticket_id=t1.id,
            phase="check_in",
            angle="front",
            damage_type="scratch",
            severity="minor",
            confidence_score=0.91,
            bounding_box=json.dumps({"x": 140, "y": 280, "w": 45, "h": 22}),
            is_new_damage=False,
            detection_method="YOLOv8_CV_Hybrid",
            comparison_summary="Pre-existing minor surface clearcoat scratch near front left lower bumper."
        )
        d2 = DamageReport(
            ticket_id=t1.id,
            phase="check_in",
            angle="left",
            damage_type="dent",
            severity="minor",
            confidence_score=0.88,
            bounding_box=json.dumps({"x": 310, "y": 195, "w": 38, "h": 35}),
            is_new_damage=False,
            detection_method="YOLOv8_CV_Hybrid",
            comparison_summary="Pre-existing shallow door ding noted on driver side panel."
        )
        db.add_all([d1, d2])

        # 7. Seed GPS Tracking Coordinates for Ticket 1 (Within Geofence)
        base_lat = settings.GEOFENCE_CENTER_LAT
        base_lng = settings.GEOFENCE_CENTER_LNG
        gps_breadcrumbs = [
            GpsTracking(
                ticket_id=t1.id,
                vehicle_id=v1.id,
                latitude=base_lat + 0.0003,
                longitude=base_lng + 0.0002,
                speed_kmh=12.4,
                heading=45.0,
                is_in_geofence=True,
                is_simulated=True,
                recorded_at=datetime.utcnow() - timedelta(minutes=12)
            ),
            GpsTracking(
                ticket_id=t1.id,
                vehicle_id=v1.id,
                latitude=base_lat + 0.0005,
                longitude=base_lng + 0.0004,
                speed_kmh=6.2,
                heading=52.0,
                is_in_geofence=True,
                is_simulated=True,
                recorded_at=datetime.utcnow() - timedelta(minutes=8)
            ),
            GpsTracking(
                ticket_id=t1.id,
                vehicle_id=v1.id,
                latitude=base_lat + 0.0006,
                longitude=base_lng + 0.0005,
                speed_kmh=0.0,
                heading=0.0,
                is_in_geofence=True,
                is_simulated=True,
                recorded_at=datetime.utcnow() - timedelta(minutes=2)
            )
        ]
        db.add_all(gps_breadcrumbs)

        # 8. Seed Security Alert for demonstration (Resolved earlier incident)
        alert1 = SecurityAlert(
            ticket_id=t1.id,
            vehicle_id=v1.id,
            alert_type="speed_violation",
            severity="medium",
            title="Speed Anomaly Detected on Incline Ramp",
            description="Vehicle speed briefly registered 38.5 km/h on valet approach ramp (speed limit: 35 km/h). Valet notified.",
            status="resolved",
            resolved_by="Alexander Vance (Admin)",
            resolved_at=datetime.utcnow() - timedelta(hours=1, minutes=45),
            created_at=datetime.utcnow() - timedelta(hours=2, minutes=10)
        )
        db.add(alert1)

        # 9. Seed Retrieval Request for Ticket 2
        retrieval_req = RetrievalRequest(
            ticket_id=t2.id,
            customer_id=customer1.id,
            assigned_staff_id=staff_profile2.id,
            requested_at=datetime.utcnow() - timedelta(minutes=7),
            estimated_retrieval_mins=4.5,
            priority_score=1.8,
            priority_level="High",
            status="assigned",
            customer_notes="Customer arriving at valet lobby in 5 minutes."
        )
        db.add(retrieval_req)

        # 10. Seed Prediction Result for Ticket 2
        pred1 = PredictionResult(
            ticket_id=t2.id,
            predicted_duration_minutes=4.5,
            baseline_duration_minutes=7.2,
            mae_margin=0.9,
            confidence_score=0.94,
            priority_recommendation="High",
            model_version="RandomForestRegressor_v1.0",
            features_snapshot=json.dumps({
                "slot_distance": 25.0,
                "floor_level": "Ground",
                "vehicle_type": "Electric",
                "staff_experience": 98,
                "hour_of_day": 18,
                "active_queue_size": 2
            })
        )
        db.add(pred1)

        # 11. Activity Logs
        log1 = ActivityLog(
            user_id=staff_user1.id,
            action="CHECK_IN_COMPLETED",
            entity_type="valet_ticket",
            entity_id=t1.id,
            details="Completed 4-point condition scan for vehicle CA-9XJ821. Parked in slot VIP-01."
        )
        log2 = ActivityLog(
            user_id=customer1.id,
            action="RETRIEVAL_REQUESTED",
            entity_type="valet_ticket",
            entity_id=t2.id,
            details="Customer initiated retrieval request via mobile app for vehicle CA-4EVA99."
        )
        db.add_all([log1, log2])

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
