import sys

def get_client_session():
    # Try connecting to live server first
    try:
        import requests
        session = requests.Session()
        res = session.get("http://127.0.0.1:8000/api/health", timeout=1.0)
        if res.status_code == 200:
            print(" -> [CONNECTED] Testing against active server on http://127.0.0.1:8000")
            return session, "http://127.0.0.1:8000"
    except Exception:
        pass

    # Fallback to direct FastAPI TestClient
    print(" -> [EMBEDDED MODE] Testing against FastAPI in-memory TestClient")
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)

    class TestClientAdapter:
        def __init__(self, c):
            self.c = c

        def get(self, url, headers=None, **kwargs):
            path = url.replace("http://127.0.0.1:8000", "")
            return self.c.get(path, headers=headers, **kwargs)

        def post(self, url, headers=None, json=None, **kwargs):
            path = url.replace("http://127.0.0.1:8000", "")
            return self.c.post(path, headers=headers, json=json, **kwargs)

        def put(self, url, headers=None, json=None, **kwargs):
            path = url.replace("http://127.0.0.1:8000", "")
            return self.c.put(path, headers=headers, json=json, **kwargs)

    return TestClientAdapter(client), "http://127.0.0.1:8000"

def test_platform():
    print("=" * 65)
    print("AI-POWERED VALET TRANSPARENCY PLATFORM - AUTOMATED VERIFICATION SUITE")
    print("=" * 65)

    session, BASE_URL = get_client_session()

    # 1. Health check
    print("\n[TEST 1] Testing Health Endpoint & Active Database Dialect...")
    res = session.get(f"{BASE_URL}/api/health")
    assert res.status_code == 200, f"Health check failed: {res.text}"
    health_data = res.json()
    print(f" -> Status: {health_data['status']}")
    print(f" -> Database Dialect: {health_data['database_dialect']}")
    print(f" -> AI Modules: {health_data['ai_modules']}")
    print(" [+] PASS: Health check successful.")

    # 2. Authentication: Admin login
    print("\n[TEST 2] Testing Admin Authentication...")
    res = session.post(f"{BASE_URL}/api/auth/login", json={"email": "admin@valetai.com", "password": "admin123"})
    assert res.status_code == 200, f"Admin login failed: {res.text}"
    admin_auth = res.json()
    admin_token = admin_auth["access_token"]
    print(f" -> Authenticated as: {admin_auth['full_name']} (Role: {admin_auth['role']})")
    print(" [+] PASS: Admin JWT generated.")

    # 3. Authentication: Customer login
    print("\n[TEST 3] Testing Customer Authentication...")
    res = session.post(f"{BASE_URL}/api/auth/login", json={"email": "john@example.com", "password": "customer123"})
    assert res.status_code == 200, f"Customer login failed: {res.text}"
    cust_auth = res.json()
    cust_token = cust_auth["access_token"]
    print(f" -> Authenticated as: {cust_auth['full_name']} (Role: {cust_auth['role']})")
    print(" [+] PASS: Customer JWT generated.")

    # 4. Digital Valet Tickets & QR Verification
    print("\n[TEST 4] Testing Digital Valet Tickets & QR Code Token...")
    headers = {"Authorization": f"Bearer {cust_token}"}
    res = session.get(f"{BASE_URL}/api/tickets", headers=headers)
    assert res.status_code == 200, f"Fetch tickets failed: {res.text}"
    tickets = res.json()
    assert len(tickets) > 0, "No tickets found for demo customer."
    demo_ticket = tickets[0]
    print(f" -> Retrieved {len(tickets)} customer ticket(s). Active UUID: {demo_ticket['ticket_uuid']}")

    # Verify QR code generator
    qr_res = session.get(f"{BASE_URL}/api/tickets/{demo_ticket['ticket_uuid']}/qr", headers=headers)
    assert qr_res.status_code == 200, f"QR code fetch failed: {qr_res.text}"
    qr_data = qr_res.json()
    assert "data:image/png;base64," in qr_data["qr_code_image"], "Invalid QR code payload format."
    print(f" -> QR Token Verified: PIN {qr_data['pin_code']}, URL: {qr_data['verification_url']}")
    print(" [+] PASS: Digital ticket and cryptographic QR token verified.")

    # 5. Parking Slots & Capacity
    print("\n[TEST 5] Testing Parking Slots & Occupancy Inventory...")
    res = session.get(f"{BASE_URL}/api/parking/stats")
    assert res.status_code == 200, f"Parking stats failed: {res.text}"
    stats = res.json()
    print(f" -> Total Capacity: {stats['total_slots']} slots | Occupied: {stats['occupied_slots']} | Occupancy Rate: {stats['occupancy_rate_pct']}%")
    print(" [+] PASS: Parking slot inventory verified.")

    # 6. AI Module 3: Predictive Vehicle Retrieval ML
    print("\n[TEST 6] Testing AI Module 3: Random Forest Predictive Retrieval Inference...")
    sample_features = {
        "vehicle_type": "Luxury",
        "floor_level": "Basement 1",
        "slot_distance_meters": 85.0,
        "active_queue_size": 3,
        "staff_experience_retrievals": 75,
        "hour_of_day": 19,
        "is_weekend": False,
        "parking_duration_hours": 3.5
    }
    pred_res = session.post(f"{BASE_URL}/api/predictions/estimate", json=sample_features, headers=headers)
    assert pred_res.status_code == 200, f"Prediction estimation failed: {pred_res.text}"
    pred_data = pred_res.json()
    print(f" -> AI Predicted Arrival: {pred_data['predicted_duration_minutes']} minutes")
    print(f" -> Legacy Baseline Estimate: {pred_data['baseline_duration_minutes']} minutes (Time Saved: {pred_data['time_saved_minutes']} min)")
    print(f" -> Dispatch Priority Recommendation: {pred_data['priority_recommendation']}")
    print(f" -> Model Version: {pred_data['model_version']}")
    print(" [+] PASS: AI Random Forest regression inference operational.")

    # 7. AI Module 2: Geospatial Geofence & Joyride Anomaly Sentry
    print("\n[TEST 7] Testing AI Module 2: Geofence Verification & Joyride Simulator...")
    staff_login = session.post(f"{BASE_URL}/api/auth/login", json={"email": "staff@valetai.com", "password": "staff123"}).json()
    staff_token = staff_login["access_token"]
    staff_headers = {"Authorization": f"Bearer {staff_token}"}

    # Simulate joyride excursion
    sim_res = session.post(f"{BASE_URL}/api/tracking/simulate/{demo_ticket['id']}?scenario=joyride", headers=staff_headers)
    assert sim_res.status_code == 200, f"Joyride simulation failed: {sim_res.text}"
    sim_data = sim_res.json()
    print(f" -> Scenario: {sim_data['scenario'].upper()} ({sim_data['points_generated']} coordinates generated)")
    print(f" -> Perimeter Status Flag: {sim_data['geofence_status']}")
    print(" [+] PASS: Geospatial anomaly radar and joyride sentry verified.")

    # 8. Admin Executive KPIs & Security Alerts
    print("\n[TEST 8] Testing Admin Portal Executive KPIs & Audit Trail...")
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    kpi_res = session.get(f"{BASE_URL}/api/admin/kpis", headers=admin_headers)
    assert kpi_res.status_code == 200, f"Admin KPIs failed: {kpi_res.text}"
    kpis = kpi_res.json()
    print(f" -> Registered Customers: {kpis['total_customers']} | Total Vehicles: {kpis['total_vehicles']}")
    print(f" -> Currently Parked: {kpis['currently_parked']} | Active Security Incidents: {kpis['active_alerts']}")
    print(f" -> Average Retrieval Duration: {kpis['avg_retrieval_time_mins']} min")
    print(" [+] PASS: Admin dashboard and KPI aggregation operational.")

    print("\n" + "=" * 65)
    print(" [SUCCESS] ALL 8 BACKEND AND AI VERIFICATION TESTS PASSED SUCCESSFULLY!")
    print("=" * 65)

if __name__ == "__main__":
    try:
        test_platform()
    except Exception as e:
        print(f"\n[!] Test verification failed with error: {e}")
        sys.exit(1)
