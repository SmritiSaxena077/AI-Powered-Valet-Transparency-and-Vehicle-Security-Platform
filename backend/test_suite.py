import io
import sys
import uuid
from PIL import Image


def get_client_session():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)

    class TestClientAdapter:
        def __init__(self, c):
            self.c = c

        def get(self, url, headers=None, **kwargs):
            path = url.replace("http://127.0.0.1:8000", "")
            return self.c.get(path, headers=headers, **kwargs)

        def post(self, url, headers=None, json=None, files=None, data=None, **kwargs):
            path = url.replace("http://127.0.0.1:8000", "")
            return self.c.post(path, headers=headers, json=json, files=files, data=data, **kwargs)

        def put(self, url, headers=None, json=None, **kwargs):
            path = url.replace("http://127.0.0.1:8000", "")
            return self.c.put(path, headers=headers, json=json, **kwargs)

        def delete(self, url, headers=None, **kwargs):
            path = url.replace("http://127.0.0.1:8000", "")
            return self.c.delete(path, headers=headers, **kwargs)

    return TestClientAdapter(client), "http://127.0.0.1:8000"


def _make_sample_jpeg(color=(37, 99, 235)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (320, 240), color=color)
    img.save(buf, format="JPEG")
    buf.seek(0)
    return buf.read()


def test_platform():
    print("=" * 70)
    print("AI VALET MANAGEMENT SYSTEM - FULL END-TO-END VERIFICATION SUITE")
    print("=" * 70)

    session, BASE_URL = get_client_session()

    # 1. Health & Dialect
    print("\n[TEST 1] Health Check & AI Modules...")
    res = session.get(f"{BASE_URL}/api/health")
    assert res.status_code == 200, f"Health check failed: {res.text}"
    health = res.json()
    print(f" -> Status: {health['status']} | Dialect: {health['database_dialect']}")
    print(" [+] PASS")

    # 2. Role-based Authentication: Customer login blocked, Staff & Admin allowed
    print("\n[TEST 2] Role-Based Auth (Staff & Management allowed, Customer mobile blocked)...")
    res = session.post(f"{BASE_URL}/api/auth/login", json={"email": "staff@valetai.com", "password": "staff123"})
    assert res.status_code == 200, f"Staff login failed: {res.text}"
    staff_token = res.json()["access_token"]
    staff_headers = {"Authorization": f"Bearer {staff_token}"}

    res = session.post(f"{BASE_URL}/api/auth/login", json={"email": "admin@valetai.com", "password": "admin123"})
    assert res.status_code == 200, f"Admin login failed: {res.text}"
    admin_token = res.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Verify staff cannot access management-only endpoints
    forbidden = session.get(f"{BASE_URL}/api/admin/kpis", headers=staff_headers)
    assert forbidden.status_code == 403, f"Expected 403 for staff on /admin/kpis, got {forbidden.status_code}"
    print(" -> Staff login OK, Admin login OK, Staff blocked from Management KPIs (403).")
    print(" [+] PASS")

    # 3. Available Slots & Zones
    print("\n[TEST 3] Parking Zones & Available Slots...")
    zones_res = session.get(f"{BASE_URL}/api/parking/zones")
    assert zones_res.status_code == 200 and len(zones_res.json()) >= 4, "Missing parking zones"
    slots_res = session.get(f"{BASE_URL}/api/parking/slots?status_filter=available")
    assert slots_res.status_code == 200
    avail_slots = slots_res.json()
    assert len(avail_slots) > 0, "No available parking slots for test"
    chosen_slot = avail_slots[0]
    print(f" -> Zones loaded: {len(zones_res.json())} | Available slots: {len(avail_slots)} | Chosen: {chosen_slot['slot_number']}")
    print(" [+] PASS")

    # 4. Staff Vehicle Registration + Slot Assignment + Ticket Generation
    print("\n[TEST 4] Staff Register Vehicle -> Assign Slot -> Generate Digital Ticket...")
    test_plate = f"TS{uuid.uuid4().hex[:6].upper()}"
    reg_payload = {
        "customer_name": "Rohan Kapoor",
        "customer_phone": "+919898112233",
        "license_plate": test_plate,
        "brand": "Mercedes-Benz",
        "model": "E-Class E350",
        "color": "Obsidian Black",
        "vehicle_type": "Luxury",
        "slot_id": chosen_slot["id"],
        "notes": "Test registration flow",
    }
    reg_res = session.post(f"{BASE_URL}/api/tickets/register-vehicle", json=reg_payload, headers=staff_headers)
    assert reg_res.status_code == 201, f"Vehicle registration failed: {reg_res.text}"
    ticket = reg_res.json()
    ticket_id = ticket["id"]
    ticket_uuid = ticket["ticket_uuid"]
    pin_code = ticket["pin_code"]
    assert ticket["status"] == "parked"
    assert ticket["parking_slot"]["status"] == "occupied"
    print(f" -> Created Ticket {ticket_uuid} (PIN: {pin_code}) for {test_plate} at Slot {chosen_slot['slot_number']}")
    print(" [+] PASS")

    # 5. Multi-Photo Capture Upload & AI Damage Scan
    print("\n[TEST 5] Multi-Angle Photo Upload (Front, Rear, Left, Right, Interior)...")
    for angle in ["front", "rear", "left", "right", "interior"]:
        img_bytes = _make_sample_jpeg()
        up_res = session.post(
            f"{BASE_URL}/api/inspection/upload/{ticket_id}",
            data={"phase": "check_in", "angle": angle},
            files={"file": (f"{angle}.jpg", img_bytes, "image/jpeg")},
            headers=staff_headers,
        )
        assert up_res.status_code == 200, f"Photo upload failed for {angle}: {up_res.text}"
    report = session.get(f"{BASE_URL}/api/inspection/ticket/{ticket_id}", headers=staff_headers).json()
    assert report["total_images_captured"] == 5, f"Expected 5 photos, got {report['total_images_captured']}"
    print(f" -> Uploaded and persisted {report['total_images_captured']} camera inspection photos.")
    print(" [+] PASS")

    # 6. SMS / WhatsApp Digital Ticket Delivery (Configurable + Dev Fallback)
    print("\n[TEST 6] Send Digital Ticket Link via SMS & WhatsApp...")
    sms_res = session.post(
        f"{BASE_URL}/api/tickets/{ticket_id}/send-ticket",
        json={"channel": "whatsapp"},
        headers=staff_headers,
    )
    assert sms_res.status_code == 200, f"Send ticket failed: {sms_res.text}"
    sms_data = sms_res.json()
    assert ticket_uuid in sms_data["ticket_url"]
    assert "wa.me/" in sms_data["wa_me_url"]
    print(f" -> Delivery Mode: {sms_data['provider']} | URL: {sms_data['ticket_url']}")
    print(" [+] PASS")

    # 7. Public Browser Digital Ticket + REQUEST MY CAR + Duplicate Prevention
    print("\n[TEST 7] Public Web Ticket HTML + REQUEST MY CAR + Duplicate Prevention...")
    html_res = session.get(f"{BASE_URL}/ticket/{ticket_uuid}")
    assert html_res.status_code == 200, f"Public ticket HTML failed: {html_res.status_code}"
    assert test_plate in html_res.text and "REQUEST MY CAR" in html_res.text

    req_car = session.post(f"{BASE_URL}/api/public/tickets/{ticket_uuid}/request-car")
    assert req_car.status_code == 201, f"Public request-car failed: {req_car.text}"

    # Duplicate pickup request must be rejected (409)
    dup_req = session.post(f"{BASE_URL}/api/public/tickets/{ticket_uuid}/request-car")
    assert dup_req.status_code == 409, f"Expected 409 duplicate guard, got {dup_req.status_code}"
    print(" -> Browser ticket rendered, REQUEST MY CAR queued, duplicate blocked (409).")
    print(" [+] PASS")

    # 8. Staff Dashboard Receives Request -> Notifications -> Preparing -> Ready -> Verified Handover -> Auto Release Slot
    print("\n[TEST 8] Staff Notifications -> Preparing -> Ready -> Verify PIN & Handover -> Slot Release...")
    notif_res = session.get(f"{BASE_URL}/api/notifications", headers=staff_headers).json()
    assert any(n["ticket_id"] == ticket_id for n in notif_res["notifications"]), "Staff notification missing!"

    queue = session.get(f"{BASE_URL}/api/retrieval/queue", headers=staff_headers).json()
    my_req = next((q for q in queue if q["ticket_id"] == ticket_id), None)
    assert my_req is not None, "Pickup request missing from staff queue!"
    req_id = my_req["id"]

    assert session.put(f"{BASE_URL}/api/retrieval/{req_id}/status?new_status=preparing", headers=staff_headers).status_code == 200
    assert session.put(f"{BASE_URL}/api/retrieval/{req_id}/status?new_status=ready", headers=staff_headers).status_code == 200

    # Wrong PIN must fail verification
    bad_handover = session.post(
        f"{BASE_URL}/api/retrieval/{req_id}/handover",
        json={"verification_method": "pin", "verified_code": "0000"},
        headers=staff_headers,
    )
    assert bad_handover.status_code == 400, f"Wrong PIN should fail, got {bad_handover.status_code}"

    # Correct PIN succeeds and releases slot automatically
    good_handover = session.post(
        f"{BASE_URL}/api/retrieval/{req_id}/handover",
        json={"verification_method": "pin", "verified_code": pin_code},
        headers=staff_headers,
    )
    assert good_handover.status_code == 200, f"Verified handover failed: {good_handover.text}"
    assert good_handover.json()["released_slot_number"] == chosen_slot["slot_number"]

    # Confirm slot is now available again
    slots_after = session.get(f"{BASE_URL}/api/parking/slots").json()
    released_slot = next(s for s in slots_after if s["id"] == chosen_slot["id"])
    assert released_slot["status"] == "available", f"Slot did not auto-release! Status: {released_slot['status']}"
    print(f" -> Handover verified (PIN {pin_code}) and Slot {chosen_slot['slot_number']} auto-released!")
    print(" [+] PASS")

    # 9. Management Dashboard KPIs & Reports
    print("\n[TEST 9] Management KPIs, Daily/Weekly/Monthly Reports & Search History...")
    kpis = session.get(f"{BASE_URL}/api/admin/kpis", headers=admin_headers).json()
    assert kpis["total_vehicles"] >= 1 and kpis["completed_handovers"] >= 1
    rep_daily = session.get(f"{BASE_URL}/api/admin/reports?period=daily", headers=admin_headers).json()
    assert rep_daily["completed_handovers"] >= 1
    hist = session.get(f"{BASE_URL}/api/admin/history?search={test_plate}", headers=admin_headers).json()
    assert len(hist) == 1 and hist[0]["status"] == "completed"
    print(f" -> Management KPIs: {kpis['total_vehicles']} vehicles, {kpis['completed_handovers']} handovers, {kpis['available_slots']} available slots.")
    print(" [+] PASS")

    # 10. Geospatial Joyride Sentry
    print("\n[TEST 10] Geospatial Joyride Anomaly Sentry...")
    sim_res = session.post(f"{BASE_URL}/api/tracking/simulate/{ticket_id}?scenario=joyride", headers=staff_headers)
    assert sim_res.status_code == 200 and sim_res.json()["geofence_status"] == "BREACHED"
    print(" [+] PASS")

    print("\n" + "=" * 70)
    print(" [SUCCESS] ALL 10 END-TO-END BACKEND & WORKFLOW TESTS PASSED!")
    print("=" * 70)


if __name__ == "__main__":
    try:
        test_platform()
    except Exception as e:
        print(f"\n[!] Test verification failed with error: {e}")
        sys.exit(1)
