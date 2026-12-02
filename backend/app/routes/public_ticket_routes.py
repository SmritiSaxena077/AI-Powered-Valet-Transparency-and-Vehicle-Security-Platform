import html
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import ValetTicket, RetrievalRequest, PredictionResult, User
from app.ai_models.retrieval_prediction.retrieval_prediction import RetrievalPredictor
from app.services.notification_service import NotificationService

router = APIRouter(tags=["Public Customer Digital Ticket"])
predictor = RetrievalPredictor()


def _format_dt(dt: datetime | None) -> str:
    if not dt:
        return "—"
    return dt.strftime("%d %b %Y, %I:%M %p")


def _serialize_public_ticket(ticket: ValetTicket, base_url: str = "") -> dict:
    v = ticket.vehicle
    slot = ticket.parking_slot
    req = ticket.retrieval_request
    handover = ticket.handover_record
    base = base_url.rstrip("/")

    images_out = [
        {
            "id": img.id,
            "angle": img.angle,
            "phase": img.phase,
            "url": f"{base}{img.file_path}" if img.file_path.startswith("/") else img.file_path,
            "uploaded_at": img.uploaded_at.isoformat() if img.uploaded_at else None,
        }
        for img in (ticket.images or [])
    ]

    status_map = {
        "requested": ("Check-In Pending", "waiting"),
        "checked_in": ("Checked In", "parked"),
        "parked": ("Safely Parked", "parked"),
        "retrieval_requested": ("Pickup Requested • In Queue", "requested"),
        "in_retrieval": ("Preparing Your Car", "preparing"),
        "ready_for_pickup": ("Ready for Pickup at Portico", "ready"),
        "completed": ("Handed Over", "completed"),
    }
    status_label, status_stage = status_map.get(ticket.status, (ticket.status.replace("_", " ").title(), ticket.status))

    return {
        "ticket_uuid": ticket.ticket_uuid,
        "customer_name": ticket.customer_name or (ticket.customer.full_name if ticket.customer else "Valet Guest"),
        "vehicle_number": v.license_plate if v else "—",
        "brand": v.make if v else "—",
        "model": v.model if v else "—",
        "color": v.color if v else "—",
        "vehicle_type": v.vehicle_type if v else "Car",
        "parking_zone": f"Zone {slot.section}" if slot else "Pending",
        "parking_floor": slot.floor_level if slot else "—",
        "parking_slot": slot.slot_number if slot else "Pending",
        "status": ticket.status,
        "status_label": status_label,
        "status_stage": status_stage,
        "pin_code": ticket.pin_code,
        "check_in_time": _format_dt(ticket.check_in_time or ticket.created_at),
        "check_out_time": _format_dt(ticket.check_out_time),
        "estimated_wait_time_mins": req.estimated_retrieval_mins if req else ticket.estimated_wait_time_mins,
        "retrieval_status": req.status if req else None,
        "can_request_car": ticket.status in ("checked_in", "parked") and req is None,
        "images": images_out,
        "handover_verified": handover is not None,
    }


@router.get("/api/public/tickets/{ticket_uuid}")
def get_public_ticket_data(ticket_uuid: str, request: Request, db: Session = Depends(get_db)):
    """Public no-login JSON API powering the mobile browser digital ticket."""
    ticket = db.query(ValetTicket).filter(ValetTicket.ticket_uuid == ticket_uuid).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Digital parking ticket not found.")
    return _serialize_public_ticket(ticket, str(request.base_url))


@router.post("/api/public/tickets/{ticket_uuid}/request-car", status_code=status.HTTP_201_CREATED)
def public_request_car(ticket_uuid: str, db: Session = Depends(get_db)):
    """
    Customer clicks REQUEST MY CAR in any mobile browser without app installation or login.
    Creates retrieval request, prevents duplicates, and notifies staff immediately.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.ticket_uuid == ticket_uuid).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Digital parking ticket not found.")

    if ticket.status == "completed":
        raise HTTPException(
            status_code=400,
            detail="This vehicle has already been handed over.",
        )

    existing_req = db.query(RetrievalRequest).filter(RetrievalRequest.ticket_id == ticket.id).first()
    if existing_req:
        raise HTTPException(
            status_code=409,
            detail=f"Pickup request already active (current status: {existing_req.status.upper()}).",
        )

    active_queue = db.query(RetrievalRequest).filter(
        RetrievalRequest.status.in_(["queued", "assigned", "preparing", "fetching"])
    ).count()

    slot_dist = ticket.parking_slot.distance_meters if ticket.parking_slot else 45.0
    floor_level = ticket.parking_slot.floor_level if ticket.parking_slot else "Ground"
    checkin_t = ticket.check_in_time or ticket.created_at or datetime.now(timezone.utc)
    if checkin_t.tzinfo is None:
        checkin_t = checkin_t.replace(tzinfo=timezone.utc)
    parking_duration_hrs = max(0.2, (datetime.now(timezone.utc) - checkin_t).total_seconds() / 3600.0)

    features = {
        "hour_of_day": datetime.now().hour,
        "is_weekend": datetime.now().weekday() >= 5,
        "vehicle_type": ticket.vehicle.vehicle_type if ticket.vehicle else "Sedan",
        "slot_distance_meters": slot_dist,
        "floor_level": floor_level,
        "active_queue_size": active_queue,
        "staff_experience_retrievals": 75,
        "parking_duration_hours": round(parking_duration_hrs, 2),
    }
    pred_result = predictor.predict_retrieval_time(features)

    now = datetime.now(timezone.utc)
    ticket.status = "retrieval_requested"
    ticket.retrieval_requested_time = now
    ticket.estimated_wait_time_mins = pred_result["predicted_duration_minutes"]

    fallback_uid = ticket.customer_id
    if fallback_uid is None:
        first_user = db.query(User).order_by(User.id.asc()).first()
        fallback_uid = first_user.id if first_user else None

    retrieval_req = RetrievalRequest(
        ticket_id=ticket.id,
        customer_id=fallback_uid,
        requester_phone=ticket.customer_phone,
        requested_at=now,
        estimated_retrieval_mins=pred_result["predicted_duration_minutes"],
        priority_score=pred_result["priority_score"],
        priority_level=pred_result["priority_recommendation"],
        status="queued",
        customer_notes="Requested by customer via mobile browser digital ticket.",
    )
    db.add(retrieval_req)

    pred_log = PredictionResult(
        ticket_id=ticket.id,
        predicted_duration_minutes=pred_result["predicted_duration_minutes"],
        baseline_duration_minutes=pred_result["baseline_duration_minutes"],
        mae_margin=1.1,
        confidence_score=0.92,
        priority_recommendation=pred_result["priority_recommendation"],
        model_version=pred_result["model_version"],
    )
    db.add(pred_log)
    db.commit()
    db.refresh(retrieval_req)

    plate = ticket.vehicle.license_plate if ticket.vehicle else ticket.ticket_uuid
    slot_num = ticket.parking_slot.slot_number if ticket.parking_slot else "Unassigned"
    NotificationService.log_activity(
        db,
        action="CUSTOMER_CAR_REQUESTED",
        entity_type="retrieval_request",
        entity_id=retrieval_req.id,
        details=f"Customer requested car {plate} (Slot {slot_num}) via web ticket {ticket.ticket_uuid}.",
    )

    return {
        "message": "Pickup request submitted! Valet staff have been notified.",
        "ticket_uuid": ticket.ticket_uuid,
        "status": retrieval_req.status,
        "estimated_wait_time_mins": retrieval_req.estimated_retrieval_mins,
        "vehicle_number": plate,
        "parking_slot": slot_num,
    }


@router.get("/ticket/{ticket_uuid}", response_class=HTMLResponse)
@router.get("/t/{ticket_uuid}", response_class=HTMLResponse)
def render_public_ticket_page(ticket_uuid: str, request: Request, db: Session = Depends(get_db)):
    """Mobile-friendly browser page for customers without installing any app."""
    ticket = db.query(ValetTicket).filter(ValetTicket.ticket_uuid == ticket_uuid).first()
    if not ticket:
        return HTMLResponse(
            content="""
            <!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
            <title>Ticket Not Found</title>
            <style>body{font-family:system-ui,sans-serif;background:#080E1E;color:#fff;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:20px;text-align:center}
            .box{background:#111A2E;padding:32px;border-radius:20px;border:1px solid #1E293B;max-width:400px}</style>
            </head><body><div class="box"><h2>Digital Ticket Not Found</h2><p style="color:#94A3B8">Please verify the valet ticket link sent to your phone.</p></div></body></html>
            """,
            status_code=404,
        )

    data = _serialize_public_ticket(ticket, "")
    photos_html = ""
    if data["images"]:
        cards = []
        for img in data["images"]:
            ang = html.escape(str(img["angle"]).upper())
            url = html.escape(str(img["url"]))
            cards.append(
                f'<div class="photo-card"><img src="{url}" alt="{ang}" loading="lazy"/><span>{ang}</span></div>'
            )
        photos_html = f'<div class="photo-grid">{"".join(cards)}</div>'
    else:
        photos_html = '<div class="empty-photos">No inspection photos attached for this check-in.</div>'

    safe_uuid = html.escape(data["ticket_uuid"])
    safe_name = html.escape(str(data["customer_name"]))
    safe_plate = html.escape(str(data["vehicle_number"]))
    safe_vehicle = html.escape(f"{data['brand']} {data['model']}")
    safe_color = html.escape(str(data["color"]))
    safe_zone = html.escape(str(data["parking_zone"]))
    safe_floor = html.escape(str(data["parking_floor"]))
    safe_slot = html.escape(str(data["parking_slot"]))
    safe_checkin = html.escape(str(data["check_in_time"]))
    safe_status_label = html.escape(str(data["status_label"]))
    safe_pin = html.escape(str(data["pin_code"] or "----"))

    html_page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AI Valet Ticket • {safe_plate}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: linear-gradient(180deg, #070D1A 0%, #0F172A 100%);
      color: #F8FAFC;
      min-height: 100vh;
      padding: 18px 14px 40px;
    }}
    .container {{ max-width: 480px; margin: 0 auto; }}
    .brand {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }}
    .brand-title {{ font-size: 20px; font-weight: 800; letter-spacing: -0.3px; display: flex; align-items: center; gap: 10px; }}
    .logo-badge {{
      width: 38px; height: 38px; border-radius: 12px;
      background: linear-gradient(135deg, #2563EB, #38BDF8);
      display: flex; align-items: center; justify-content: center; font-weight: 900;
    }}
    .ticket-id {{ font-size: 12px; color: #93C5FD; background: rgba(37,99,235,0.18); padding: 6px 10px; border-radius: 99px; border: 1px solid rgba(56,189,248,0.3); font-weight: 700; }}
    .card {{
      background: #111A2E;
      border: 1px solid rgba(148, 163, 184, 0.16);
      border-radius: 22px;
      padding: 20px;
      margin-bottom: 14px;
      box-shadow: 0 14px 36px rgba(0,0,0,0.35);
    }}
    .status-pill {{
      display: inline-flex; align-items: center; gap: 8px;
      padding: 8px 14px; border-radius: 99px; font-size: 13px; font-weight: 700;
      margin-bottom: 14px;
      background: rgba(16,185,129,0.16); color: #34D399; border: 1px solid rgba(16,185,129,0.35);
    }}
    .status-pill.requested {{ background: rgba(245,158,11,0.16); color: #FBBF24; border-color: rgba(245,158,11,0.35); }}
    .status-pill.preparing {{ background: rgba(56,189,248,0.16); color: #38BDF8; border-color: rgba(56,189,248,0.35); }}
    .status-pill.ready {{ background: rgba(16,185,129,0.22); color: #6EE7B7; border-color: rgba(16,185,129,0.5); }}
    .status-pill.completed {{ background: rgba(148,163,184,0.18); color: #CBD5E1; border-color: rgba(148,163,184,0.3); }}
    .plate {{ font-size: 26px; font-weight: 900; letter-spacing: 1px; margin: 2px 0 4px; color: #FFFFFF; }}
    .vehicle-sub {{ color: #94A3B8; font-size: 14px; margin-bottom: 16px; }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
    .info-box {{
      background: #0B1325; border: 1px solid rgba(148,163,184,0.12);
      border-radius: 14px; padding: 12px;
    }}
    .info-label {{ font-size: 11px; color: #64748B; text-transform: uppercase; letter-spacing: 0.6px; margin-bottom: 4px; }}
    .info-val {{ font-size: 14px; font-weight: 700; color: #F1F5F9; }}
    .pin-banner {{
      margin-top: 12px; background: rgba(37,99,235,0.14);
      border: 1px dashed rgba(56,189,248,0.45); border-radius: 14px;
      padding: 12px 14px; display: flex; justify-content: space-between; align-items: center;
    }}
    .pin-code {{ font-size: 22px; font-weight: 900; letter-spacing: 4px; color: #38BDF8; }}
    .section-title {{ font-size: 15px; font-weight: 800; margin: 0 0 12px; color: #E2E8F0; }}
    .photo-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
    .photo-card {{ position: relative; border-radius: 14px; overflow: hidden; border: 1px solid rgba(148,163,184,0.18); background: #0B1325; }}
    .photo-card img {{ width: 100%; height: 125px; object-fit: cover; display: block; }}
    .photo-card span {{
      position: absolute; bottom: 6px; left: 6px; font-size: 10px; font-weight: 800;
      background: rgba(8,14,30,0.85); color: #38BDF8; padding: 3px 8px; border-radius: 8px;
    }}
    .empty-photos {{ color: #64748B; font-size: 13px; text-align: center; padding: 16px; }}
    .cta-btn {{
      width: 100%; padding: 18px; border: none; border-radius: 16px;
      font-size: 16px; font-weight: 800; letter-spacing: 0.4px; cursor: pointer;
      color: #FFFFFF; background: linear-gradient(135deg, #2563EB, #1D4ED8);
      box-shadow: 0 10px 25px rgba(37,99,235,0.4); transition: opacity 0.2s;
    }}
    .cta-btn:disabled {{ opacity: 0.55; cursor: not-allowed; box-shadow: none; background: #1E293B; }}
    .feedback {{ margin-top: 12px; font-size: 13px; text-align: center; color: #93C5FD; min-height: 18px; }}
    .footer-note {{ text-align: center; color: #64748B; font-size: 11px; margin-top: 10px; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="brand">
      <div class="brand-title"><div class="logo-badge">V</div> AI Valet</div>
      <div class="ticket-id">{safe_uuid}</div>
    </div>

    <div class="card">
      <div id="statusPill" class="status-pill {html.escape(data['status_stage'])}">● <span id="statusLabel">{safe_status_label}</span></div>
      <div class="plate">{safe_plate}</div>
      <div class="vehicle-sub">{safe_vehicle} • {safe_color}</div>

      <div class="grid">
        <div class="info-box"><div class="info-label">Customer</div><div class="info-val">{safe_name}</div></div>
        <div class="info-box"><div class="info-label">Check-In Time</div><div class="info-val">{safe_checkin}</div></div>
        <div class="info-box"><div class="info-label">Parking Zone &amp; Floor</div><div class="info-val">{safe_zone} • {safe_floor}</div></div>
        <div class="info-box"><div class="info-label">Assigned Slot</div><div class="info-val" style="color:#38BDF8">{safe_slot}</div></div>
      </div>

      <div class="pin-banner">
        <div>
          <div style="font-size:11px;color:#94A3B8;font-weight:700;">PICKUP VERIFICATION PIN</div>
          <div style="font-size:11px;color:#64748B;">Show this PIN to the valet attendant at handover</div>
        </div>
        <div class="pin-code">{safe_pin}</div>
      </div>
    </div>

    <div class="card">
      <button id="requestBtn" class="cta-btn" {"disabled" if not data["can_request_car"] else ""} onclick="requestCar()">
        {"REQUEST MY CAR" if data["can_request_car"] else safe_status_label.upper()}
      </button>
      <div id="feedback" class="feedback">
        {"Tap above when you are ready for your vehicle." if data["can_request_car"] else "Live status updates automatically."}
      </div>
    </div>

    <div class="card">
      <h3 class="section-title">Vehicle Inspection Photographs</h3>
      {photos_html}
    </div>

    <div class="footer-note">No app installation required • Powered by AI Valet Management</div>
  </div>

  <script>
    const ticketUuid = {repr(data["ticket_uuid"])};

    async function refreshStatus() {{
      try {{
        const r = await fetch(`/api/public/tickets/${{ticketUuid}}`);
        if (!r.ok) return;
        const d = await r.json();
        const pill = document.getElementById('statusPill');
        const label = document.getElementById('statusLabel');
        const btn = document.getElementById('requestBtn');
        const fb = document.getElementById('feedback');
        pill.className = 'status-pill ' + d.status_stage;
        label.textContent = d.status_label;
        if (d.can_request_car) {{
          btn.disabled = false;
          btn.textContent = 'REQUEST MY CAR';
        }} else {{
          btn.disabled = true;
          btn.textContent = d.status_label.toUpperCase();
          if (d.estimated_wait_time_mins && d.status_stage !== 'completed' && d.status_stage !== 'ready') {{
            fb.textContent = `Estimated arrival: ~${{d.estimated_wait_time_mins}} mins`;
          }} else if (d.status_stage === 'ready') {{
            fb.textContent = 'Your car is ready at the valet portico!';
          }} else if (d.status_stage === 'completed') {{
            fb.textContent = 'Vehicle handed over safely. Thank you!';
          }}
        }}
      }} catch (_) {{}}
    }}

    async function requestCar() {{
      const btn = document.getElementById('requestBtn');
      const fb = document.getElementById('feedback');
      btn.disabled = true;
      btn.textContent = 'NOTIFYING VALET STAFF...';
      try {{
        const res = await fetch(`/api/public/tickets/${{ticketUuid}}/request-car`, {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }}
        }});
        const payload = await res.json();
        if (res.ok) {{
          fb.textContent = payload.message + (payload.estimated_wait_time_mins ? ` (ETA ~${{payload.estimated_wait_time_mins}} min)` : '');
          await refreshStatus();
        }} else {{
          fb.textContent = payload.detail || 'Could not request vehicle.';
          await refreshStatus();
        }}
      }} catch (e) {{
        fb.textContent = 'Network error. Please try again.';
        btn.disabled = false;
        btn.textContent = 'REQUEST MY CAR';
      }}
    }}

    setInterval(refreshStatus, 4000);
  </script>
</body>
</html>"""
    return HTMLResponse(content=html_page)
