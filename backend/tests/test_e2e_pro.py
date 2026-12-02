import io
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone

# Isolate test DB cleanly before importing app modules
_tmp_dir = tempfile.mkdtemp(prefix="ai_valet_test_")
os.environ["DB_DIALECT"] = "sqlite"
os.environ["DATABASE_URL"] = ""
os.environ["SUPABASE_DB_URL"] = ""
os.environ["SQLITE_DB_PATH"] = os.path.join(_tmp_dir, "test_valet.db")
os.environ["UPLOAD_DIR"] = os.path.join(_tmp_dir, "uploads")
os.environ["INSPECTION_DIR"] = os.path.join(_tmp_dir, "inspections")
os.environ["SECRET_KEY"] = "test-only-super-secure-secret-key-32chars"
os.environ["SMS_PROVIDER"] = "dev_fallback"

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from app.main import app  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.database.init_db import init_db, cleanup_demo_data  # noqa: E402
from app.models.models import (  # noqa: E402
    OtpVerification, ValetTicket, Vehicle, ParkingZone, ParkingSlot, ArchivedDemoBackup
)
from app.routes.retrieval_routes import _hash_otp  # noqa: E402


def _make_jpeg_bytes(color=(30, 100, 200)) -> bytes:
    img = Image.new("RGB", (120, 90), color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def run_all_tests():
    init_db()
    client = TestClient(app)

    # TC 1: Management logs in & views actual empty-clean dashboard stats
    res = client.post("/api/auth/login", json={"email": "admin@valetai.com", "password": "admin123"})
    assert res.status_code == 200, res.text
    admin_tok = res.json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    kpis0 = client.get("/api/admin/kpis", headers=admin_hdr)
    assert kpis0.status_code == 200, kpis0.text
    k0 = kpis0.json()
    assert k0["total_vehicles"] == 0, f"Expected 0 demo vehicles, got {k0}"
    assert k0["currently_parked"] == 0
    assert k0["total_revenue"] == 0.0
    assert k0["total_slots"] == 28

    # Unauthenticated endpoints must be blocked (except health & token-protected public routes)
    assert client.get("/api/parking/zones").status_code == 401
    assert client.get("/api/parking/slots").status_code == 401
    assert client.get("/api/security/summary").status_code == 401

    # Single Super Admin enforcement: creating second admin must fail
    sec_admin = client.post(
        "/api/auth/register",
        headers=admin_hdr,
        json={"email": "secondadmin@valetai.com", "password": "password123", "full_name": "Fake Admin", "role": "admin"},
    )
    assert sec_admin.status_code == 403, sec_admin.text

    # Zone duplicate case-insensitive prevention + edit + deactivate
    z_dup = client.post("/api/parking/zones", headers=admin_hdr, json={"code": "vip", "name": "Duplicate", "floor_level": "Ground"})
    assert z_dup.status_code == 400, z_dup.text
    z_new = client.post("/api/parking/zones", headers=admin_hdr, json={"code": "VIP2", "name": "VIP Lounge 2", "floor_level": "Ground"})
    assert z_new.status_code == 201, z_new.text
    z_new_id = z_new.json()["id"]
    z_dup2 = client.post("/api/parking/zones", headers=admin_hdr, json={"code": "vip2", "name": "VIP Lounge 2", "floor_level": "Ground"})
    assert z_dup2.status_code == 400
    z_edit = client.put(f"/api/parking/zones/{z_new_id}", headers=admin_hdr, json={"name": "VIP Lounge Updated", "is_active": False})
    assert z_edit.status_code == 200 and z_edit.json()["is_active"] is False

    # TC 2: Management adds a valet staff account
    st_res = client.post(
        "/api/admin/staff",
        headers=admin_hdr,
        json={
            "full_name": "Ravi Kumar",
            "email": "ravi.staff@valetai.com",
            "password": "password123",
            "phone_number": "+919876500001",
            "salary_inr": 25000.0,
        },
    )
    assert st_res.status_code == 201, st_res.text

    # TC 3: Valet staff logs in
    st_login = client.post("/api/auth/login", json={"email": "ravi.staff@valetai.com", "password": "password123"})
    assert st_login.status_code == 200, st_login.text
    staff_tok = st_login.json()["access_token"]
    staff_hdr = {"Authorization": f"Bearer {staff_tok}"}

    # TC 19: Unauthorized valet staff cannot access Management Portal data
    for m_ep in ["/api/admin/kpis", "/api/admin/staff", "/api/admin/reports?period=daily", "/api/admin/logs", "/api/payments", "/api/security/alerts"]:
        r_forbid = client.get(m_ep, headers=staff_hdr)
        assert r_forbid.status_code == 403, f"Staff accessed {m_ep}: {r_forbid.status_code}"

    # TC 4 & 6: Staff registers real vehicle and assigns available parking slot
    slots = client.get("/api/parking/slots?status_filter=available", headers=staff_hdr).json()
    slot_id = slots[0]["id"]
    reg_res = client.post(
        "/api/tickets/register-vehicle",
        headers=staff_hdr,
        json={
            "customer_name": "Arjun Mehta",
            "customer_phone": "+919811112222",
            "license_plate": "DL01AB4321",
            "brand": "Hyundai",
            "model": "Creta",
            "color": "Obsidian Black",
            "vehicle_type": "SUV",
            "slot_id": slot_id,
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    ticket = reg_res.json()
    ticket_id = ticket["id"]
    vehicle_id = ticket["vehicle_id"]
    pub_token = ticket["public_access_token"]
    assert pub_token and len(pub_token) >= 20

    # TC 5: Staff captures multiple Before Parking photos
    for ang in ("front", "rear", "left", "right"):
        up = client.post(
            f"/api/inspection/upload/{ticket_id}",
            headers=staff_hdr,
            data={"phase": "before_parking", "angle": ang},
            files={"file": (f"{ang}.jpg", _make_jpeg_bytes(), "image/jpeg")},
        )
        assert up.status_code == 200, up.text
        assert up.json()["vehicle_id"] == vehicle_id
        assert up.json()["phase"] == "before_parking"

    # TC 7: Customer receives digital ticket link using unguessable token
    send_res = client.post(f"/api/tickets/{ticket_id}/send-ticket", headers=staff_hdr, json={"channel": "whatsapp"})
    assert send_res.status_code == 200, send_res.text
    assert pub_token in send_res.json()["ticket_url"]

    # TC 8: Customer opens ticket via token (guessable ticket_uuid must NOT work)
    assert client.get(f"/api/public/tickets/{ticket['ticket_uuid']}").status_code == 404
    pub_page = client.get(f"/ticket/{pub_token}")
    assert pub_page.status_code == 200 and "DL01AB4321" in pub_page.text and "WHERE IS MY CAR?" in pub_page.text

    # TC 11: Real GPS transmission with valid vehicle_id & mismatch rejection
    bad_gps = client.post(
        "/api/tracking/log",
        headers=staff_hdr,
        json={"ticket_id": ticket_id, "vehicle_id": 999999, "latitude": 27.4924, "longitude": 77.6737},
    )
    assert bad_gps.status_code == 400
    good_gps1 = client.post(
        "/api/tracking/log",
        headers=staff_hdr,
        json={
            "ticket_id": ticket_id, "vehicle_id": vehicle_id,
            "latitude": 27.4924, "longitude": 77.6737,
            "speed_kmh": 0.0, "heading": 90.0, "accuracy_meters": 6.0, "is_simulated": False,
        },
    )
    assert good_gps1.status_code == 200, good_gps1.text

    # TC 12: Suspicious movement triggers real security alerts in Management Portal
    breach_gps = client.post(
        "/api/tracking/log",
        headers=staff_hdr,
        json={
            "ticket_id": ticket_id, "vehicle_id": vehicle_id,
            "latitude": 27.5200, "longitude": 77.7100,
            "speed_kmh": 62.0, "heading": 120.0, "accuracy_meters": 5.0, "is_simulated": False,
        },
    )
    assert breach_gps.status_code == 200 and breach_gps.json()["is_in_geofence"] is False
    alerts = client.get("/api/security/alerts", headers=admin_hdr).json()
    assert len(alerts) >= 1 and any(a["license_plate"] == "DL01AB4321" for a in alerts)

    # TC 9 & 10: Customer views parking location & requests car -> staff sees pickup request & advances stages
    pub_json = client.get(f"/api/public/tickets/{pub_token}").json()
    assert pub_json["where_is_my_car"]["gps_available"] is True
    req_car = client.post(f"/api/public/tickets/{pub_token}/request-car")
    assert req_car.status_code == 201, req_car.text
    assert req_car.json()["estimated_wait_time_mins"] >= 2.0

    q_list = client.get("/api/retrieval/queue", headers=staff_hdr).json()
    assert len(q_list) == 1 and q_list[0]["license_plate"] == "DL01AB4321"
    req_id = q_list[0]["id"]

    for stage in ("locating", "preparing", "on_the_way", "ready"):
        st_upd = client.put(f"/api/retrieval/{req_id}/status?new_status={stage}", headers=staff_hdr)
        assert st_upd.status_code == 200, st_upd.text

    # TC 13: Verified Payment Settlement & Digital Receipt (unverified direct pay blocked)
    assert client.post(f"/api/tickets/{ticket_id}/pay", headers=staff_hdr).status_code == 400
    settle = client.post(
        f"/api/payments/{ticket_id}/record-desk-settlement",
        headers=staff_hdr,
        json={"payment_method": "upi_terminal", "reference_id": "UPI123456789"},
    )
    assert settle.status_code == 200 and settle.json()["payment_status"] == "paid"
    receipt = client.get(f"/receipt/{pub_token}")
    assert receipt.status_code == 200 and "INR 118.00" in receipt.text

    # TC 18 (part 1): Capture After Handover photo (same vehicle_id, does not replace before_parking)
    up_after = client.post(
        f"/api/inspection/upload/{ticket_id}",
        headers=staff_hdr,
        data={"phase": "after_handover", "angle": "front"},
        files={"file": ("after_front.jpg", _make_jpeg_bytes((220, 40, 40)), "image/jpeg")},
    )
    assert up_after.status_code == 200
    insp = client.get(f"/api/inspection/ticket/{ticket_id}", headers=staff_hdr).json()
    assert len(insp["before_parking_photos"]) == 4 and len(insp["after_handover_photos"]) == 1
    assert len(insp["side_by_side_comparison"]) >= 1

    # TC 14 & 15: Staff initiates OTP; wrong OTP is blocked; OTP never shown in API response
    init_otp = client.post(f"/api/retrieval/ticket/{ticket_id}/initiate-handover", headers=staff_hdr)
    assert init_otp.status_code == 200
    assert "otp_code" not in init_otp.json()

    wrong_otp = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-handover", headers=staff_hdr, json={"otp_code": "000000"})
    assert wrong_otp.status_code == 400

    # Set a deterministic OTP hash directly in DB for verification test (simulating customer reading SMS)
    db = SessionLocal()
    otp_row = db.query(OtpVerification).filter(OtpVerification.ticket_id == ticket_id, OtpVerification.status == "active").first()
    assert otp_row is not None
    otp_row.otp_hash = _hash_otp("654321", otp_row.salt)
    db.commit()
    db.close()

    # TC 16: Verified OTP completes handover and releases parking slot
    good_otp = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-handover", headers=staff_hdr, json={"otp_code": "654321"})
    assert good_otp.status_code == 200, good_otp.text
    assert good_otp.json()["released_slot_number"] == slots[0]["slot_number"]

    # Reuse of already-verified OTP must be blocked
    reuse_otp = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-handover", headers=staff_hdr, json={"otp_code": "654321"})
    assert reuse_otp.status_code == 400

    # TC 17: Dashboard KPIs & Daily/Weekly/Monthly reports reflect real updates
    k_after = client.get("/api/admin/kpis", headers=admin_hdr).json()
    assert k_after["total_vehicles"] == 1
    assert k_after["currently_parked"] == 0
    assert k_after["completed_handovers"] == 1
    assert k_after["total_revenue"] == 118.0

    rep_daily = client.get("/api/admin/reports?period=daily", headers=admin_hdr).json()
    assert rep_daily["total_checkins"] == 1 and rep_daily["completed_handovers"] == 1 and rep_daily["total_revenue"] == 118.0
    rep_old = client.get("/api/admin/reports?period=daily&date_str=2020-01-01", headers=admin_hdr).json()
    assert rep_old["total_checkins"] == 0 and rep_old["total_revenue"] == 0.0

    # TC 20: Thank You page appears + feedback saved
    ty_page = client.get(f"/ticket/{pub_token}")
    assert ty_page.status_code == 200 and "Thank You for Choosing" in ty_page.text
    fb_res = client.post(f"/api/public/tickets/{pub_token}/feedback", json={"rating": 5, "feedback": "Fast and secure!"})
    assert fb_res.status_code == 200

    # Extra verification: cleanup_demo_data safely archives & deletes demo rows while preserving real ticket_id
    db = SessionLocal()
    demo_v = Vehicle(license_plate="CA-4EVA99", make="Tesla", model="Model Y", color="White")
    db.add(demo_v)
    db.commit()
    db.refresh(demo_v)
    vip_slot = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "VIP-01").first()
    vip_slot.status = "occupied"
    demo_t = ValetTicket(
        ticket_uuid="TKT-VALET-202601", vehicle_id=demo_v.id, slot_id=vip_slot.id,
        customer_name="Johnathan Hayes", status="parked", fee=30.0
    )
    orphan_t = ValetTicket(
        ticket_uuid="TKT-ORPHAN1", vehicle_id=vehicle_id, slot_id=None,
        customer_name="Smriti Saxena", status="requested", fee=105.0
    )
    db.add_all([demo_t, orphan_t])
    db.commit()

    clean_res = cleanup_demo_data(db, force=True)
    assert clean_res["deleted_tickets"] == 2, clean_res
    assert db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first() is not None
    assert db.query(ParkingSlot).filter(ParkingSlot.slot_number == "VIP-01").first().status == "available"
    assert db.query(ArchivedDemoBackup).count() >= 1
    db.close()

    print("ALL 20 END-TO-END TEST CASES PASSED!")


if __name__ == "__main__":
    run_all_tests()
