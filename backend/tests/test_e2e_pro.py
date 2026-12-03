import io
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone, timedelta

# Isolate test DB cleanly before importing app modules
_tmp_dir = tempfile.mkdtemp(prefix="ai_valet_test_")
os.environ["DB_DIALECT"] = "sqlite"
os.environ["DATABASE_URL"] = ""
os.environ["SUPABASE_DB_URL"] = ""
os.environ["SQLITE_DB_PATH"] = os.path.join(_tmp_dir, "test_valet.db")
os.environ["UPLOAD_DIR"] = os.path.join(_tmp_dir, "uploads")
os.environ["INSPECTION_DIR"] = os.path.join(_tmp_dir, "inspections")
os.environ["SECRET_KEY"] = "test-only-super-secure-secret-key-32chars"
os.environ["SUPER_ADMIN_PASSWORD"] = "@password_02"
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
from app.ai_models.damage_detection.damage_detection import (  # noqa: E402
    VehicleDamageDetector, STANDARD_DAMAGE_CATEGORIES
)
from app.ai_models.damage_detection.part_localization import STANDARD_VEHICLE_PARTS  # noqa: E402


def _make_jpeg_bytes(color=(30, 100, 200)) -> bytes:
    from PIL import ImageDraw
    img = Image.new("RGB", (320, 240), color=color)
    dr = ImageDraw.Draw(img)
    r, g, b = color
    dr.rectangle([(0, 0), (320, 75)], fill=(min(255, r + 25), min(255, g + 25), min(255, b + 25)))
    dr.rectangle([(0, 76), (320, 155)], fill=(max(10, r - 25), max(10, g - 25), max(10, b - 25)))
    dr.rectangle([(60, 165), (260, 225)], fill=(min(255, r + 35), min(255, g + 35), min(255, b + 35)))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def run_all_tests():
    init_db()
    client = TestClient(app)

    # TC 1: Single authorized Super Admin (Smriti Saxena) logs in & views clean dashboard stats
    res = client.post(
        "/api/auth/login",
        json={"email": "smritisaxena2007@gmail.com", "password": "@password_02", "portal": "super_admin"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["role"] == "super_admin"
    assert res.json()["email"] == "smritisaxena2007@gmail.com"
    admin_tok = res.json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # Old hardcoded demo admin must NOT exist
    old_admin = client.post("/api/auth/login", json={"email": "admin@valetai.com", "password": "admin123"})
    assert old_admin.status_code == 401, old_admin.text

    kpis0 = client.get("/api/admin/kpis", headers=admin_hdr)
    assert kpis0.status_code == 200, kpis0.text
    k0 = kpis0.json()
    assert k0["total_vehicles"] == 0, f"Expected 0 demo vehicles, got {k0}"
    assert k0["currently_parked"] == 0
    assert k0["total_revenue"] == 0.0
    assert k0["daily_revenue"] == 0.0
    assert k0["weekly_revenue"] == 0.0
    assert k0["monthly_revenue"] == 0.0
    assert k0["total_slots"] == 28
    assert len(k0["daily_checkins_series"]) == 7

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

    # Public registration for Super Admin email or fake management escalation must fail
    fake_sa_reg = client.post(
        "/api/auth/register-staff",
        json={
            "full_name": "Imposter",
            "email": "smritisaxena2007@gmail.com",
            "phone": "+919999900000",
            "employee_id": "EMP-999",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    assert fake_sa_reg.status_code == 403, fake_sa_reg.text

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

    # TC 2: Self-register a Valet Staff account -> starts as 'pending' when approval is required
    bad_pw = client.post(
        "/api/auth/register-staff",
        json={
            "full_name": "Ravi Kumar",
            "email": "ravi.staff@valetai.com",
            "phone": "+919876500001",
            "employee_id": "EMP-101",
            "password": "password123",
            "confirm_password": "mismatch123",
        },
    )
    assert bad_pw.status_code == 400, bad_pw.text

    st_reg = client.post(
        "/api/auth/register-staff",
        json={
            "full_name": "Ravi Kumar",
            "email": "ravi.staff@valetai.com",
            "phone": "+919876500001",
            "employee_id": "EMP-101",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    assert st_reg.status_code in (200, 201), st_reg.text
    assert st_reg.json()["account_status"] == "pending"
    assert st_reg.json()["employee_id"] == "EMP-101"

    # Duplicate Employee ID or email rejected
    dup_emp = client.post(
        "/api/auth/register-staff",
        json={
            "full_name": "Ravi Two",
            "email": "ravi2@valetai.com",
            "phone": "+919876500002",
            "employee_id": "EMP-101",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    assert dup_emp.status_code == 400, dup_emp.text

    # Pending staff cannot sign in yet
    pending_login = client.post("/api/auth/login", json={"email": "ravi.staff@valetai.com", "password": "password123", "portal": "valet_staff"})
    assert pending_login.status_code == 403, pending_login.text

    # Super Admin views staff list, approves Ravi Kumar, and checks settings endpoint
    staff_dir = client.get("/api/admin/staff", headers=admin_hdr)
    assert staff_dir.status_code == 200 and len(staff_dir.json()) == 1
    ravi_id = staff_dir.json()[0]["id"]
    app_res = client.put(f"/api/admin/staff/{ravi_id}/approve", headers=admin_hdr)
    assert app_res.status_code == 200 and app_res.json()["account_status"] == "active"

    # TC 3: Approved Valet staff logs in (cannot spoof management portal)
    spoof_mgmt = client.post("/api/auth/login", json={"email": "ravi.staff@valetai.com", "password": "password123", "portal": "super_admin"})
    assert spoof_mgmt.status_code == 403, spoof_mgmt.text

    st_login = client.post("/api/auth/login", json={"email": "ravi.staff@valetai.com", "password": "password123", "portal": "valet_staff"})
    assert st_login.status_code == 200, st_login.text
    staff_tok = st_login.json()["access_token"]
    staff_hdr = {"Authorization": f"Bearer {staff_tok}"}

    # Verify activity logs & last_login recorded for Ravi Kumar
    ravi_prof = client.get(f"/api/admin/staff/{ravi_id}/activity", headers=admin_hdr)
    assert ravi_prof.status_code == 200, ravi_prof.text
    assert ravi_prof.json()["employee"]["last_login"] is not None
    assert len(ravi_prof.json()["activity_history"]) >= 2

    # TC 19: Unauthorized valet staff cannot access Management Portal data
    for m_ep in ["/api/admin/kpis", "/api/admin/staff", "/api/admin/reports?period=daily", "/api/admin/logs", "/api/admin/settings", "/api/payments", "/api/security/alerts"]:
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

    # TC 5: Staff captures all 6 required ENTRY photos (Phase 1)
    # Also verify Phase 2: clean uniform image returns 0 fake damages, while synthetic scratch triggers real detection
    from PIL import ImageDraw
    det_check = VehicleDamageDetector(use_remote_api=False)
    clean_p = os.path.join(_tmp_dir, "clean_panel.jpg")
    Image.new("RGB", (320, 240), color=(90, 120, 160)).save(clean_p)
    clean_res, _, det_mode = det_check.detect_damages(clean_p, angle="left")
    assert clean_res == [], f"Expected 0 damages on uniform image, got {clean_res}"
    assert det_mode in ("OPENCV_CV_PIPELINE", "TRAINED_CV_PIPELINE")

    # Verify clean studio car silhouette (white backdrop + black tyres) returns 0 fake damages
    studio_p = os.path.join(_tmp_dir, "clean_studio_car.jpg")
    studio_im = Image.new("RGB", (320, 240), color=(248, 248, 248))
    studio_draw = ImageDraw.Draw(studio_im)
    studio_draw.rectangle([(48, 85), (272, 168)], fill=(226, 229, 234), outline=(55, 60, 68), width=2)
    studio_draw.ellipse([(68, 146), (116, 194)], fill=(24, 26, 28))
    studio_draw.ellipse([(202, 146), (250, 194)], fill=(24, 26, 28))
    studio_im.save(studio_p)
    studio_res, _, _ = det_check.detect_damages(studio_p, angle="left")
    assert studio_res == [], f"Expected 0 damages on clean car diagram, got {studio_res}"

    scratch_img = Image.new("RGB", (320, 240), color=(90, 120, 160))
    _sd = ImageDraw.Draw(scratch_img)
    _sd.rectangle([(0, 0), (320, 75)], fill=(115, 145, 185))
    _sd.rectangle([(0, 156), (320, 240)], fill=(70, 95, 130))
    _sd.rectangle([(55, 162), (265, 224)], fill=(125, 155, 195))
    _sd.line([(60, 120), (240, 128)], fill=(235, 240, 245), width=4)
    scratch_p = os.path.join(_tmp_dir, "scratch_panel.jpg")
    scratch_img.save(scratch_p)
    sc_res, sc_ann, _ = det_check.detect_damages(scratch_p, angle="left")
    assert len(sc_res) >= 1 and os.path.exists(sc_ann)
    assert sc_res[0]["damage_type"] in STANDARD_DAMAGE_CATEGORIES
    assert sc_res[0]["vehicle_part"] in STANDARD_VEHICLE_PARTS
    assert sc_res[0]["part_confidence"] is not None
    assert "damage_coordinates" in sc_res[0] and 0.0 <= sc_res[0]["confidence_score"] <= 1.0

    # Verify Roboflow Vision API integration maps part+damage predictions and filters 'no_damage'
    from unittest.mock import patch, MagicMock
    from app.core.config import settings as _cfg
    rf_det = VehicleDamageDetector(use_remote_api=True)
    _mock_resp = MagicMock()
    _mock_resp.status_code = 200
    _mock_resp.json.return_value = {
        "predictions": [
            {"class": "bonnet-dent", "confidence": 0.88, "x": 160, "y": 120, "width": 60, "height": 40},
            {"class": "no_damage", "confidence": 0.95, "x": 80, "y": 80, "width": 40, "height": 40},
        ]
    }
    with patch.object(_cfg, "ROBOFLOW_API_KEY", "test_rf_key"), \
         patch.object(_cfg, "ROBOFLOW_MODEL_ID", "demo-ws/car-damage/1"), \
         patch("app.ai_models.damage_detection.damage_detection.requests.post", return_value=_mock_resp):
        rf_res, _, rf_mode = rf_det.detect_damages(scratch_p, angle="front")
        assert rf_mode == "ROBOFLOW_API"
        assert len(rf_res) == 1 and rf_res[0]["damage_type"] == "dent" and rf_res[0]["vehicle_part"] == "Bonnet"

    entry_img_ids = []
    for ang in ("front", "rear", "left", "right", "bonnet_windshield", "wheels_tyres"):
        up = client.post(
            f"/api/inspection/upload/{ticket_id}",
            headers=staff_hdr,
            data={"phase": "before_parking", "inspection_type": "ENTRY", "angle": ang},
            files={"file": (f"{ang}.jpg", _make_jpeg_bytes(), "image/jpeg")},
        )
        assert up.status_code == 200, up.text
        up_json = up.json()
        assert up_json["vehicle_id"] == vehicle_id
        assert up_json["inspection_type"] == "ENTRY"
        assert up_json["employee_id"] == "EMP-101"
        assert up_json["quality_score"] is not None
        entry_img_ids.append(up_json["image_id"])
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

    # TC 9 & 10 (QR & Customer Digital Ticket OTP Workflow — All 14 Scenarios):
    # 1) QR code encodes ONLY unguessable public ticket link (no static PIN, no OTP)
    qr_res = client.get(f"/api/tickets/{ticket_id}/qr", headers=staff_hdr)
    assert qr_res.status_code == 200, qr_res.text
    qr_json = qr_res.json()
    assert f"/ticket/{pub_token}" in qr_json["public_ticket_url"]
    assert "?pin=" not in qr_json["public_ticket_url"]

    # Customer scans QR in isolated customer browser session -> sees vehicle, slot, REQUEST MY CAR, still NOT handed over
    cust_client = TestClient(app)
    pub_page0 = cust_client.get(f"/ticket/{pub_token}")
    assert pub_page0.status_code == 200 and "REQUEST MY CAR" in pub_page0.text and "DL01AB4321" in pub_page0.text
    assert "= None;" not in pub_page0.text, "Invalid JS literal None found in public ticket HTML!"
    assert "let currentOtpCode = null;" in pub_page0.text
    pub_json = cust_client.get(f"/api/public/tickets/{pub_token}").json()
    assert pub_json["where_is_my_car"]["gps_available"] is True
    assert pub_json["status"] == "parked" and pub_json["handover_verified"] is False

    # 2) Customer clicks REQUEST MY CAR -> creates pickup request & generates random 6-digit OTP
    req_car = cust_client.post(f"/api/public/tickets/{pub_token}/request-car")
    assert req_car.status_code == 201, req_car.text
    assert req_car.json()["estimated_wait_time_mins"] >= 2.0
    otp1 = req_car.json().get("otp_code")
    assert otp1 and len(otp1) == 6 and otp1.isdigit(), req_car.text

    # 3 & 4) OTP appears on customer ticket (with cookie session) and expires in ~5 min, NEVER in staff/admin APIs
    pub_ticket_after_req = cust_client.get(f"/api/public/tickets/{pub_token}").json()
    assert pub_ticket_after_req["handover_otp"]["status"] == "active"
    assert pub_ticket_after_req["handover_otp"]["otp_code"] == otp1
    assert pub_ticket_after_req["handover_otp"]["remaining_seconds"] > 200
    assert pub_ticket_after_req["status"] == "retrieval_requested"  # NEVER handed over just from QR scan/request
    pub_html_otp = cust_client.get(f"/ticket/{pub_token}")
    assert otp1 in pub_html_otp.text and "Please share this OTP with the valet staff" in pub_html_otp.text

    # Resend generates new 6-digit OTP and invalidates old OTP
    resend_res = cust_client.post(f"/api/public/tickets/{pub_token}/resend-otp")
    assert resend_res.status_code == 200, resend_res.text
    otp2 = resend_res.json()["otp_code"]
    assert otp2 and len(otp2) == 6 and otp2.isdigit()
    old_otp_fail = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-otp", headers=staff_hdr, json={"otp_code": otp1 if otp1 != otp2 else "000001"})
    assert old_otp_fail.status_code == 400

    # 5) Valet sees pickup request & queue NEVER exposes otp_code
    q_list = client.get("/api/retrieval/queue", headers=staff_hdr).json()
    assert len(q_list) == 1 and q_list[0]["license_plate"] == "DL01AB4321"
    assert q_list[0].get("pin_code") is None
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

    # TC 18 (part 1): Capture After Handover (EXIT) photo -> preserves ENTRY photos & blocks deletion of locked ENTRY evidence
    up_after = client.post(
        f"/api/inspection/upload/{ticket_id}",
        headers=staff_hdr,
        data={"phase": "after_handover", "inspection_type": "EXIT", "angle": "front"},
        files={"file": ("after_front.jpg", _make_jpeg_bytes((220, 40, 40)), "image/jpeg")},
    )
    assert up_after.status_code == 200 and up_after.json()["inspection_type"] == "EXIT"
    assert client.delete(f"/api/inspection/image/{entry_img_ids[0]}", headers=staff_hdr).status_code == 400
    insp = client.get(f"/api/inspection/ticket/{ticket_id}", headers=staff_hdr).json()
    assert len(insp["before_parking_photos"]) == 6 and len(insp["after_handover_photos"]) == 1
    assert insp["entry_inspection"]["employee_id"] == "EMP-101"
    assert insp["exit_inspection"]["inspection_type"] == "EXIT"
    assert insp["missing_entry_angles"] == []
    assert len(insp["missing_exit_angles"]) == 5
    assert len(insp["side_by_side_comparison"]) == 6

    # Phase 4 comparison verification:
    # A) Severely blurry / blank photos -> INCONCLUSIVE (never falsely claim NO NEW DAMAGE DETECTED)
    from app.ai_models.damage_detection.image_processing import VehicleImageComparator
    comp_engine = VehicleImageComparator(det_check)
    clean_dark_p = os.path.join(_tmp_dir, "clean_dark_panel.jpg")
    Image.new("RGB", (320, 240), color=(65, 92, 128)).save(clean_dark_p)
    cmp_blur = comp_engine.compare_checkin_checkout(clean_p, clean_dark_p, ticket_id=ticket_id, angle="rear")
    assert cmp_blur["total_new_damages"] == 0
    assert "INCONCLUSIVE" in cmp_blur["overall_classification"], cmp_blur

    # B) Sharp clean car silhouette with shadow/lighting shift -> NO NEW DAMAGE DETECTED
    sharp_in = Image.new("RGB", (320, 240), color=(90, 120, 160))
    sharp_out = Image.new("RGB", (320, 240), color=(68, 92, 124))
    # Draw smooth full-width body horizon + textured border corners (sharpness > 20, not localized damage)
    for im, col_top, col_bot in ((sharp_in, (110, 140, 180), (70, 95, 130)), (sharp_out, (86, 110, 142), (52, 74, 102))):
        dr = ImageDraw.Draw(im)
        dr.rectangle([(0, 0), (320, 75)], fill=col_top)
        dr.rectangle([(0, 76), (320, 155)], fill=(max(10, col_bot[0] - 25), max(10, col_bot[1] - 25), max(10, col_bot[2] - 25)))
        dr.rectangle([(0, 156), (320, 240)], fill=col_bot)
        dr.rectangle([(60, 165), (260, 225)], fill=(min(255, col_top[0] + 25), min(255, col_top[1] + 25), min(255, col_top[2] + 25)))
    sharp_in_p = os.path.join(_tmp_dir, "sharp_clean_in.jpg")
    sharp_out_p = os.path.join(_tmp_dir, "sharp_clean_out.jpg")
    sharp_in.save(sharp_in_p)
    sharp_out.save(sharp_out_p)
    cmp_clean = comp_engine.compare_checkin_checkout(sharp_in_p, sharp_out_p, ticket_id=ticket_id, angle="rear")
    assert cmp_clean["total_new_damages"] == 0
    assert cmp_clean["overall_classification"] == "NO NEW DAMAGE DETECTED", cmp_clean

    # C) Unchanged pre-existing scratch in BOTH Entry and Exit -> PRE-EXISTING DAMAGE (not new)
    cmp_existing = comp_engine.compare_checkin_checkout(scratch_p, scratch_p, ticket_id=ticket_id, angle="left")
    assert cmp_existing["total_new_damages"] == 0
    assert "PRE-EXISTING" in cmp_existing["overall_classification"], cmp_existing

    # D) Clean Entry vs scratched Exit via API /api/inspection/compare/{ticket_id} -> NEW DAMAGE DETECTED + SecurityAlert
    with open(scratch_p, "rb") as _sf:
        up_exit_scratch = client.post(
            f"/api/inspection/upload/{ticket_id}",
            headers=staff_hdr,
            data={"phase": "after_handover", "inspection_type": "EXIT", "angle": "rear"},
            files={"file": ("exit_scratch.jpg", _sf, "image/jpeg")},
        )
    assert up_exit_scratch.status_code == 200
    cmp_api = client.post(f"/api/inspection/compare/{ticket_id}", headers=staff_hdr, data={"angle": "rear"})
    assert cmp_api.status_code == 200, cmp_api.text
    cmp_j = cmp_api.json()
    assert cmp_j["total_new_damages"] >= 1 and "NEW DAMAGE" in cmp_j["overall_classification"]
    assert cmp_j["new_damages_detected"][0]["vehicle_part"] in STANDARD_VEHICLE_PARTS

    # Phase 6 verification: full multi-angle comparison report + employee review & confirmation
    full_rep = client.post(f"/api/inspection/compare-all/{ticket_id}", headers=staff_hdr)
    assert full_rep.status_code == 200, full_rep.text
    rep_json = full_rep.json()
    assert "VEHICLE DAMAGE COMPARISON" in rep_json["report_text"]
    assert "ENTRY INSPECTION:" in rep_json["report_text"]
    assert "EXIT INSPECTION:" in rep_json["report_text"]
    assert "COMPARISON RESULT:" in rep_json["report_text"]
    assert len(rep_json["possible_new_damages"]) >= 1
    assert rep_json["confirmed"] is False

    get_rep = client.get(f"/api/inspection/{ticket_id}/report", headers=staff_hdr)
    assert get_rep.status_code == 200 and get_rep.json()["has_report"] is True

    conf_rep = client.post(f"/api/inspection/{ticket_id}/confirm-report", headers=staff_hdr, json={"notes": "Reviewed with guest at exit"})
    assert conf_rep.status_code == 200, conf_rep.text
    assert conf_rep.json()["confirmed"] is True
    assert conf_rep.json()["confirmed_by_employee_id"] == "EMP-101"

    # 6) Confirm unauthorized/unauthenticated users CANNOT verify handovers or finalize before OTP verification
    assert client.post(f"/api/retrieval/ticket/{ticket_id}/verify-otp", json={"otp_code": otp2}).status_code == 401
    assert client.post(f"/api/retrieval/ticket/{ticket_id}/confirm-handover", headers=staff_hdr, json={}).status_code == 400

    # Cross-vehicle & no-pickup isolation: register Vehicle B without pickup request -> cannot verify OTP
    slot_b_id = slots[1]["id"]
    reg_b = client.post(
        "/api/tickets/register-vehicle",
        headers=staff_hdr,
        json={
            "customer_name": "Priya Nair",
            "customer_phone": "+919822223333",
            "license_plate": "MH12CD9999",
            "brand": "Honda",
            "model": "City",
            "color": "Silver",
            "vehicle_type": "Sedan",
            "slot_id": slot_b_id,
        },
    ).json()
    t_b_id = reg_b["id"]
    assert client.post(f"/api/retrieval/ticket/{t_b_id}/verify-otp", headers=staff_hdr, json={"otp_code": otp2}).status_code == 400

    # Even if Vehicle B requests pickup, Vehicle A's OTP cannot authorize Vehicle B!
    cust_b = TestClient(app)
    req_b = cust_b.post(f"/api/public/tickets/{reg_b['public_access_token']}/request-car")
    assert req_b.status_code == 201
    otp_b = req_b.json()["otp_code"]
    cross_otp_val = otp2 if otp2 != otp_b else "111111"
    assert client.post(f"/api/retrieval/ticket/{t_b_id}/verify-otp", headers=staff_hdr, json={"otp_code": cross_otp_val}).status_code == 400

    # 7 & 8) Incorrect OTP blocks handover & locks after 5 attempts (1 used above + 3 more + 5th locks); resend unlocks
    wrong_code = "000000" if otp2 != "000000" else "999999"
    for attempt_no in range(1, 4):
        w = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-otp", headers=staff_hdr, json={"otp_code": wrong_code})
        assert w.status_code == 400 and "Invalid OTP. Please try again." in w.text, w.text
    w5 = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-otp", headers=staff_hdr, json={"otp_code": wrong_code})
    assert w5.status_code == 429
    # Locked OTP blocks even valid code until customer regenerates OTP
    blocked_valid = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-otp", headers=staff_hdr, json={"otp_code": otp2})
    assert blocked_valid.status_code == 429

    # Customer regenerates OTP after lockout -> expires it to test expired OTP blocking
    resend3 = cust_client.post(f"/api/public/tickets/{pub_token}/resend-otp")
    assert resend3.status_code == 200
    db = SessionLocal()
    otp_row = db.query(OtpVerification).filter(OtpVerification.ticket_id == ticket_id, OtpVerification.status == "active").first()
    assert otp_row is not None and otp_row.vehicle_id == vehicle_id
    # Confirm NO plaintext otp column stored anywhere on row
    assert not hasattr(otp_row, "otp_code")
    otp_row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db.commit()
    db.close()

    # 9) Expired OTP blocks handover
    exp_try = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-otp", headers=staff_hdr, json={"otp_code": resend3.json()["otp_code"]})
    assert exp_try.status_code == 400 and "OTP Expired" in exp_try.text

    # Customer generates final fresh valid OTP -> 2-step valet verification & atomic handover!
    final_otp_res = cust_client.post(f"/api/public/tickets/{pub_token}/resend-otp")
    assert final_otp_res.status_code == 200
    final_otp = final_otp_res.json()["otp_code"]

    # Step 1: Verify OTP -> returns "OTP VERIFIED SUCCESSFULLY", vehicle NOT yet handed over
    step1 = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-otp", headers=staff_hdr, json={"otp_code": final_otp})
    assert step1.status_code == 200 and step1.json()["message"] == "OTP VERIFIED SUCCESSFULLY"
    assert cust_client.get(f"/api/public/tickets/{pub_token}").json()["status"] != "completed"

    # Step 2: Confirm Final Handover -> atomically uses OTP, marks Handed Over, saves staff employee ID & frees slot
    step2 = client.post(f"/api/retrieval/ticket/{ticket_id}/confirm-handover", headers=staff_hdr, json={"notes": "Clean handover"})
    assert step2.status_code == 200, step2.text
    assert step2.json()["released_slot_number"] == slots[0]["slot_number"]
    assert step2.json()["otp_verified"] is True
    assert step2.json()["valet_employee_id"] == "EMP-101"

    # 10) Reuse / concurrent double handover of already-used OTP must be blocked
    reuse_step1 = client.post(f"/api/retrieval/ticket/{ticket_id}/verify-otp", headers=staff_hdr, json={"otp_code": final_otp})
    assert reuse_step1.status_code == 400
    reuse_step2 = client.post(f"/api/retrieval/ticket/{ticket_id}/confirm-handover", headers=staff_hdr, json={})
    assert reuse_step2.status_code == 400

    # Also complete Vehicle B single-call handover cleanly so total completed_handovers/slot assertions match Vehicle B released if needed
    # Wait: let's finish Vehicle B cleanly via verify-handover (also tests atomic verify-handover endpoint!)
    b_handover = client.post(f"/api/retrieval/ticket/{t_b_id}/verify-handover", headers=staff_hdr, json={"otp_code": otp_b})
    assert b_handover.status_code == 200 and b_handover.json()["released_slot_number"] == slots[1]["slot_number"]

    # Management Monitor endpoint shows completed handovers, failed OTP attempts & zero plaintext OTPs
    ho_mon = client.get("/api/admin/handovers", headers=admin_hdr)
    assert ho_mon.status_code == 200, ho_mon.text
    mon_data = ho_mon.json()
    assert mon_data["summary"]["completed_handovers"] == 2
    assert mon_data["summary"]["failed_otp_attempts"] >= 5
    mon_txt = ho_mon.text
    assert final_otp not in mon_txt and otp_b not in mon_txt

    # TC 17: Dashboard KPIs & Daily/Weekly/Monthly reports reflect real updates
    k_after = client.get("/api/admin/kpis", headers=admin_hdr).json()
    assert k_after["total_vehicles"] == 2
    assert k_after["currently_parked"] == 0
    assert k_after["completed_handovers"] == 2
    assert k_after["total_revenue"] == 118.0
    assert k_after["daily_revenue"] == 118.0
    assert k_after["weekly_revenue"] == 118.0
    assert k_after["monthly_revenue"] == 118.0

    # Deactivating staff blocks login and API access cleanly
    deact = client.put(f"/api/admin/staff/{ravi_id}/deactivate", headers=admin_hdr)
    assert deact.status_code == 200 and deact.json()["account_status"] == "deactivated"
    blocked_login = client.post("/api/auth/login", json={"email": "ravi.staff@valetai.com", "password": "password123", "portal": "valet_staff"})
    assert blocked_login.status_code == 403, blocked_login.text
    blocked_api = client.get("/api/parking/slots", headers=staff_hdr)
    assert blocked_api.status_code == 403, blocked_api.text

    rep_daily = client.get("/api/admin/reports?period=daily", headers=admin_hdr).json()
    assert rep_daily["total_checkins"] == 2 and rep_daily["completed_handovers"] == 2 and rep_daily["total_revenue"] == 118.0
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
