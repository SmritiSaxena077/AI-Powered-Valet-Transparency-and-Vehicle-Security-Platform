import html
import time
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.models.models import (
    ValetTicket, RetrievalRequest, PredictionResult, GpsTracking, Payment
)
from app.services.eta_service import estimate_retrieval_eta
from app.services.notification_service import NotificationService
from app.routes.payment_routes import ensure_ticket_payment_record
from app.utils.qr_generator import generate_ticket_qr_base64

router = APIRouter(tags=["Public Customer Digital Ticket & Receipts"])

_RATE_BUCKET: dict = defaultdict(list)


def _check_rate_limit(key: str, max_calls: int = 20, window_secs: int = 60):
    now = time.time()
    bucket = [ts for ts in _RATE_BUCKET[key] if (now - ts) < window_secs]
    if len(bucket) >= max_calls:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment.")
    bucket.append(now)
    _RATE_BUCKET[key] = bucket


def _format_local_dt(dt: Optional[datetime]) -> str:
    if not dt:
        return "—"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    local_tz = timezone(timedelta(minutes=settings.FACILITY_TZ_OFFSET_MINUTES))
    return dt.astimezone(local_tz).strftime("%d %b %Y, %I:%M %p")


class FeedbackSubmitRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    feedback: Optional[str] = Field(None, max_length=1000)


def _get_ticket_by_token(db: Session, token: str) -> ValetTicket:
    clean = (token or "").strip()
    if len(clean) < 16:
        raise HTTPException(status_code=404, detail="Invalid or incomplete digital ticket token.")
    ticket = db.query(ValetTicket).filter(ValetTicket.public_access_token == clean).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Digital parking ticket not found.")
    return ticket


def _map_customer_status(ticket: ValetTicket, req: Optional[RetrievalRequest]) -> tuple:
    if ticket.status == "completed":
        return "Handed Over", "completed", 6
    if ticket.status == "ready_for_pickup" or (req and req.status == "ready"):
        return "Ready At Exit Gate", "ready", 5
    if req:
        st = (req.status or "").lower()
        if st in ("fetching", "on_the_way"):
            return "On The Way To Exit", "on_the_way", 4
        if st in ("preparing", "assigned"):
            return "Vehicle Being Retrieved", "preparing", 3
        if st == "locating":
            return "Locating Vehicle", "locating", 2
        if st == "queued":
            return "Request Received", "requested", 1
    if ticket.status == "in_retrieval":
        return "Vehicle Being Retrieved", "preparing", 3
    if ticket.status == "retrieval_requested":
        return "Request Received", "requested", 1
    if ticket.status in ("parked", "checked_in"):
        return "Safely Parked", "parked", 0
    return ticket.status.replace("_", " ").title(), ticket.status, 0


def _serialize_public_ticket(db: Session, ticket: ValetTicket, base_url: str = "") -> dict:
    v = ticket.vehicle
    slot = ticket.parking_slot
    req = ticket.retrieval_request
    handover = ticket.handover_record
    payment = ensure_ticket_payment_record(db, ticket)
    base = base_url.rstrip("/")

    # Real non-simulated GPS location only
    real_gps = (
        db.query(GpsTracking)
        .filter(GpsTracking.ticket_id == ticket.id, GpsTracking.is_simulated == False)
        .order_by(GpsTracking.recorded_at.desc())
        .first()
    )

    eta_mins = None
    if req and req.status not in ("delivered", "ready"):
        eta_info = estimate_retrieval_eta(db, ticket)
        eta_mins = eta_info["estimated_mins"]
        req.estimated_retrieval_mins = eta_mins
        ticket.estimated_wait_time_mins = eta_mins
        db.commit()
    elif req and req.status == "ready":
        eta_mins = 0.0

    before_images = []
    after_images = []
    for img in sorted(ticket.images or [], key=lambda x: x.uploaded_at or datetime.min):
        phase = "after_handover" if (img.phase in ("after_handover", "check_out")) else "before_parking"
        item = {
            "id": img.id,
            "angle": img.angle,
            "phase": phase,
            "url": img.file_path if str(img.file_path).startswith("http") else f"{base}{img.file_path}",
            "uploaded_at": _format_local_dt(img.uploaded_at),
        }
        if phase == "after_handover":
            after_images.append(item)
        else:
            before_images.append(item)

    status_label, status_stage, step_index = _map_customer_status(ticket, req)

    return {
        "ticket_uuid": ticket.ticket_uuid,
        "public_access_token": ticket.public_access_token,
        "company_name": settings.COMPANY_NAME,
        "valet_contact": settings.VALET_SUPPORT_PHONE,
        "customer_name": ticket.customer_name or "Valet Guest",
        "vehicle_number": v.license_plate if v else "—",
        "brand": v.make if v else "—",
        "model": v.model if v else "—",
        "color": v.color if v else "—",
        "vehicle_type": v.vehicle_type if v else "Car",
        "parking_zone": f"Zone {slot.section}" if slot else (f"Released ({handover.released_slot_number})" if handover else "Pending"),
        "parking_floor": slot.floor_level if slot else "—",
        "parking_slot": slot.slot_number if slot else (handover.released_slot_number if handover else "Pending"),
        "status": ticket.status,
        "status_label": status_label,
        "status_stage": status_stage,
        "retrieval_step": step_index,
        "check_in_time": _format_local_dt(ticket.check_in_time or ticket.created_at),
        "check_out_time": _format_local_dt(handover.handover_time if handover else ticket.check_out_time),
        "estimated_wait_time_mins": eta_mins,
        "can_request_car": ticket.status in ("checked_in", "parked") and req is None,
        "where_is_my_car": {
            "zone": f"Zone {slot.section}" if slot else (handover.released_slot_number if handover else "Unassigned"),
            "floor": slot.floor_level if slot else "—",
            "slot": slot.slot_number if slot else (handover.released_slot_number if handover else "Unassigned"),
            "gps_available": real_gps is not None,
            "latitude": real_gps.latitude if real_gps else None,
            "longitude": real_gps.longitude if real_gps else None,
            "gps_updated_at": _format_local_dt(real_gps.recorded_at) if real_gps else None,
            "accuracy_meters": real_gps.accuracy_meters if real_gps else None,
        },
        "payment": {
            "receipt_number": payment.receipt_number,
            "amount": payment.amount,
            "tax_amount": payment.tax_amount,
            "total_amount": payment.total_amount,
            "currency": payment.currency,
            "payment_status": payment.payment_status,
            "payment_method": payment.payment_method,
            "paid_at": _format_local_dt(payment.paid_at),
            "receipt_url": f"{base}/receipt/{ticket.public_access_token}",
        },
        "before_images": before_images,
        "after_images": after_images,
        "images": before_images + after_images,
        "handover_verified": handover is not None,
        "customer_rating": ticket.customer_rating,
        "customer_feedback": ticket.customer_feedback,
    }


@router.get("/api/public/tickets/{token}")
def get_public_ticket_data(token: str, request: Request, db: Session = Depends(get_db)):
    """Public token-protected JSON API powering customer browser ticket and Thank You state."""
    ticket = _get_ticket_by_token(db, token)
    return _serialize_public_ticket(db, ticket, str(request.base_url))


@router.get("/api/public/tickets/{token}/receipt")
def get_public_payment_receipt(token: str, request: Request, db: Session = Depends(get_db)):
    """Public token-protected itemized payment receipt & QR data."""
    ticket = _get_ticket_by_token(db, token)
    data = _serialize_public_ticket(db, ticket, str(request.base_url))
    qr_b64 = generate_ticket_qr_base64(
        f"{str(request.base_url).rstrip('/')}/receipt/{ticket.public_access_token}",
        ticket.ticket_uuid,
    )
    return {
        "company_name": settings.COMPANY_NAME,
        "ticket_uuid": data["ticket_uuid"],
        "customer_name": data["customer_name"],
        "vehicle_number": data["vehicle_number"],
        "brand_model": f"{data['brand']} {data['model']}",
        "check_in_time": data["check_in_time"],
        "check_out_time": data["check_out_time"],
        "parking_location": f"{data['parking_zone']} • {data['parking_floor']} • Slot {data['parking_slot']}",
        "payment": data["payment"],
        "qr_code_image": qr_b64,
    }


@router.post("/api/public/tickets/{token}/request-car", status_code=status.HTTP_201_CREATED)
def public_request_car(token: str, request: Request, db: Session = Depends(get_db)):
    """
    Customer clicks REQUEST MY CAR in any mobile browser without app login.
    Requires valid unguessable ticket token, enforces rate limit, computes queue-based ETA,
    and notifies valet staff immediately.
    """
    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(f"req_car:{client_ip}:{token}", max_calls=10, window_secs=60)

    ticket = _get_ticket_by_token(db, token)
    if ticket.status == "completed":
        raise HTTPException(status_code=400, detail="This vehicle has already been handed over.")

    existing = db.query(RetrievalRequest).filter(RetrievalRequest.ticket_id == ticket.id).first()
    if existing:
        return {
            "message": "Your pickup request is already active.",
            "ticket_uuid": ticket.ticket_uuid,
            "status": existing.status,
            "estimated_wait_time_mins": existing.estimated_retrieval_mins,
        }

    eta_info = estimate_retrieval_eta(db, ticket)
    now = datetime.now(timezone.utc)
    ticket.status = "retrieval_requested"
    ticket.retrieval_requested_time = now
    ticket.estimated_wait_time_mins = eta_info["estimated_mins"]

    p_level = eta_info["priority_recommendation"]
    p_score = 1.8 if p_level == "High" else (2.5 if p_level == "Urgent" else 1.0)

    retrieval_req = RetrievalRequest(
        ticket_id=ticket.id,
        requester_phone=ticket.customer_phone,
        requested_at=now,
        estimated_retrieval_mins=eta_info["estimated_mins"],
        priority_score=p_score,
        priority_level=p_level,
        status="queued",
        customer_notes="Requested via Customer Digital Ticket",
    )
    db.add(retrieval_req)
    db.add(PredictionResult(
        ticket_id=ticket.id,
        predicted_duration_minutes=eta_info["estimated_mins"],
        baseline_duration_minutes=eta_info["baseline_mins"],
        mae_margin=1.1,
        confidence_score=0.92,
        priority_recommendation=p_level,
        model_version=eta_info["model_version"],
    ))
    db.commit()
    db.refresh(retrieval_req)

    plate = ticket.vehicle.license_plate if ticket.vehicle else ticket.ticket_uuid
    slot_num = ticket.parking_slot.slot_number if ticket.parking_slot else "Unassigned"
    NotificationService.log_activity(
        db,
        action="CUSTOMER_CAR_REQUESTED",
        entity_type="retrieval_request",
        entity_id=retrieval_req.id,
        details=f"Customer requested car {plate} (Slot {slot_num}) via secure ticket {ticket.ticket_uuid}.",
    )

    return {
        "message": f"Your vehicle will be ready at the exit gate in approximately {eta_info['estimated_mins']} minutes.",
        "ticket_uuid": ticket.ticket_uuid,
        "status": retrieval_req.status,
        "estimated_wait_time_mins": eta_info["estimated_mins"],
        "vehicle_number": plate,
        "parking_slot": slot_num,
    }


@router.post("/api/public/tickets/{token}/feedback")
def submit_customer_feedback(
    token: str,
    payload: FeedbackSubmitRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """Stores customer rating (1-5) and feedback from the post-handover Thank You page."""
    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(f"feedback:{client_ip}:{token}", max_calls=10, window_secs=60)

    ticket = _get_ticket_by_token(db, token)
    if ticket.status != "completed":
        raise HTTPException(status_code=400, detail="Feedback can be submitted after vehicle handover.")

    ticket.customer_rating = payload.rating
    ticket.customer_feedback = payload.feedback.strip() if payload.feedback else None
    db.commit()

    NotificationService.log_activity(
        db,
        action="CUSTOMER_FEEDBACK_SUBMITTED",
        entity_type="valet_ticket",
        entity_id=ticket.id,
        details=f"Customer rated handover {payload.rating}/5 for {ticket.ticket_uuid}.",
    )
    return {"message": "Thank you for your feedback!", "rating": ticket.customer_rating}


@router.get("/ticket/{token}", response_class=HTMLResponse)
@router.get("/t/{token}", response_class=HTMLResponse)
def render_public_ticket_page(token: str, request: Request, db: Session = Depends(get_db)):
    """Mobile-friendly no-app customer digital ticket, live retrieval ETA, and Thank You experience."""
    try:
        ticket = _get_ticket_by_token(db, token)
    except HTTPException:
        return HTMLResponse(
            content="""
            <!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
            <title>Digital Ticket Not Found</title>
            <style>body{font-family:system-ui,sans-serif;background:#070D1A;color:#F8FAFC;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:20px;text-align:center}
            .box{background:#111A2E;padding:32px;border-radius:20px;border:1px solid #233354;max-width:420px}</style>
            </head><body><div class="box"><h2>Digital Ticket Not Found</h2><p style="color:#94A3B8">Please verify the secure valet link sent to your phone.</p></div></body></html>
            """,
            status_code=404,
        )

    data = _serialize_public_ticket(db, ticket, str(request.base_url))

    def _render_gallery(items, empty_msg):
        if not items:
            return f'<div class="empty-photos">{html.escape(empty_msg)}</div>'
        cards = []
        for img in items:
            ang = html.escape(str(img["angle"]).upper())
            ts = html.escape(str(img["uploaded_at"]))
            url = html.escape(str(img["url"]))
            cards.append(
                f'<div class="photo-card"><img src="{url}" alt="{ang}" loading="lazy"/>'
                f'<div class="photo-meta"><span>{ang}</span><small>{ts}</small></div></div>'
            )
        return f'<div class="photo-grid">{"".join(cards)}</div>'

    before_html = _render_gallery(data["before_images"], "No before-parking photos attached.")
    after_html = _render_gallery(data["after_images"], "After-handover photos appear once vehicle handover inspection completes.")

    gps = data["where_is_my_car"]
    if gps["gps_available"]:
        maps_url = f"https://maps.google.com/?q={gps['latitude']},{gps['longitude']}"
        gps_block = (
            f'<div class="gps-box online"><strong>Live Tracker Connected</strong><br/>'
            f'Coordinates: {gps["latitude"]:.5f}, {gps["longitude"]:.5f} • '
            f'Updated: {html.escape(str(gps["gps_updated_at"]))}<br/>'
            f'<a href="{maps_url}" target="_blank" style="color:#38BDF8;font-weight:700">Open Last Known Pin in Maps</a></div>'
        )
    else:
        gps_block = (
            f'<div class="gps-box offline">No active GPS beacon attached — vehicle is stationed at '
            f'<strong>{html.escape(data["parking_zone"])} ({html.escape(data["parking_floor"])}) • Slot {html.escape(data["parking_slot"])}</strong>.</div>'
        )

    pay = data["payment"]
    pay_badge = html.escape(str(pay["payment_status"]).upper())
    is_completed = data["status"] == "completed"

    steps = [
        (1, "Request Received"),
        (2, "Locating Vehicle"),
        (3, "Being Retrieved"),
        (4, "On Way To Exit"),
        (5, "Ready At Exit Gate"),
        (6, "Handed Over"),
    ]
    step_items = []
    cur_step = data["retrieval_step"]
    for idx, lbl in steps:
        cls = "step done" if cur_step >= idx else "step"
        step_items.append(f'<div class="{cls}"><span class="dot">{idx}</span><span>{lbl}</span></div>')
    steps_html = f'<div class="steps-grid">{"".join(step_items)}</div>'

    thank_you_html = ""
    if is_completed:
        rated_val = data["customer_rating"]
        thank_you_html = f"""
        <div class="card thankyou-card">
          <div style="font-size:28px;margin-bottom:6px">Thank You for Choosing {html.escape(data["company_name"])}!</div>
          <p style="color:#CBD5E1;margin:0 0 12px;line-height:1.5">
            Your vehicle <strong>{html.escape(data["vehicle_number"])}</strong> has been successfully handed over at
            <strong>{html.escape(data["check_out_time"])}</strong>.<br/>We hope to serve you again.
          </p>
          <a class="receipt-btn" href="{html.escape(pay["receipt_url"])}" target="_blank">Download / View Final Payment Receipt</a>
          <div style="margin-top:16px;padding-top:14px;border-top:1px solid #233354">
            <div style="font-size:13px;font-weight:700;margin-bottom:8px">Rate Your Valet Experience</div>
            <div class="stars" id="starsRow">
              {''.join([f'<button type="button" class="star-btn {"active" if rated_val and i <= rated_val else ""}" onclick="setRating({i})">{i}★</button>' for i in range(1, 6)])}
            </div>
            <textarea id="fbText" rows="2" placeholder="Optional feedback..." style="width:100%;margin-top:8px;padding:10px;border-radius:10px;background:#0B1325;color:#F8FAFC;border:1px solid #233354">{html.escape(data["customer_feedback"] or "")}</textarea>
            <button type="button" class="cta-btn" style="margin-top:8px;padding:10px" onclick="submitFeedback()">Submit Feedback</button>
            <div id="fbStatus" class="feedback"></div>
          </div>
        </div>
        """

    eta_line = ""
    if data["estimated_wait_time_mins"] and data["status_stage"] not in ("completed", "ready"):
        eta_line = f"Your vehicle will be ready at the exit gate in approximately {data['estimated_wait_time_mins']} minutes (estimate)."
    elif data["status_stage"] == "ready":
        eta_line = "Your vehicle is READY at the Exit Gate! Please verify OTP with valet staff."
    elif data["can_request_car"]:
        eta_line = "Tap REQUEST MY CAR when you are ready to leave."
    else:
        eta_line = "Live status updates automatically."

    html_page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AI Valet Pro • {html.escape(data["vehicle_number"])}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; background:linear-gradient(180deg,#070D1A 0%,#0F172A 100%); color:#F8FAFC; min-height:100vh; padding:18px 14px 44px; }}
    .container {{ max-width:520px; margin:0 auto; }}
    .card {{ background:#111A2E; border:1px solid #233354; border-radius:18px; padding:18px; margin-bottom:14px; }}
    .thankyou-card {{ border-color:#10B981; background:linear-gradient(135deg,#0B2922 0%,#111A2E 100%); }}
    .brand {{ display:flex; align-items:center; justify-content:space-between; margin-bottom:14px; }}
    .brand-title {{ font-size:19px; font-weight:800; }}
    .plate {{ font-size:25px; font-weight:900; letter-spacing:1px; color:#38BDF8; }}
    .grid {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:12px; }}
    .info-box {{ background:#0B1325; border:1px solid #1E293B; border-radius:12px; padding:10px 12px; }}
    .info-label {{ font-size:11px; color:#94A3B8; font-weight:600; }}
    .info-val {{ font-size:13.5px; font-weight:700; margin-top:2px; word-break:break-word; }}
    .status-pill {{ display:inline-block; padding:5px 12px; border-radius:999px; font-size:12px; font-weight:800; background:#1D355E; color:#38BDF8; margin-top:6px; }}
    .cta-btn {{ width:100%; padding:15px; border:none; border-radius:14px; font-size:15px; font-weight:800; background:#2563EB; color:#fff; cursor:pointer; }}
    .cta-btn:disabled {{ background:#1E293B; color:#94A3B8; cursor:not-allowed; }}
    .receipt-btn {{ display:inline-block; padding:11px 16px; border-radius:12px; background:#10B981; color:#fff; font-weight:800; text-decoration:none; font-size:13px; }}
    .feedback {{ margin-top:10px; font-size:13px; color:#CBD5E1; text-align:center; }}
    .gps-box {{ padding:12px; border-radius:12px; font-size:12.5px; line-height:1.45; margin-top:10px; }}
    .gps-box.online {{ background:#0D2E2A; border:1px solid #10B981; }}
    .gps-box.offline {{ background:#0B1325; border:1px solid #233354; color:#CBD5E1; }}
    .steps-grid {{ display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-top:12px; }}
    .step {{ background:#0B1325; border:1px solid #1E293B; border-radius:10px; padding:8px; font-size:11px; color:#64748B; display:flex; align-items:center; gap:6px; }}
    .step.done {{ border-color:#38BDF8; color:#F8FAFC; background:#132645; }}
    .dot {{ width:18px; height:18px; border-radius:50%; background:#1E293B; display:inline-flex; align-items:center; justify-content:center; font-weight:800; font-size:10px; flex-shrink:0; }}
    .step.done .dot {{ background:#2563EB; color:#fff; }}
    .photo-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:10px; }}
    .photo-card {{ background:#0B1325; border:1px solid #233354; border-radius:12px; overflow:hidden; }}
    .photo-card img {{ width:100%; height:130px; object-fit:cover; display:block; }}
    .photo-meta {{ padding:6px 8px; display:flex; justify-content:space-between; align-items:center; font-size:10px; color:#94A3B8; }}
    .empty-photos {{ font-size:12.5px; color:#94A3B8; padding:10px 0; }}
    .stars {{ display:flex; gap:6px; justify-content:center; }}
    .star-btn {{ padding:8px 12px; border-radius:10px; border:1px solid #233354; background:#0B1325; color:#94A3B8; font-weight:800; cursor:pointer; }}
    .star-btn.active {{ background:#F59E0B; color:#070D1A; border-color:#F59E0B; }}
    .section-title {{ margin:0 0 8px; font-size:15px; font-weight:800; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="brand">
      <div class="brand-title">{html.escape(data["company_name"])}</div>
      <div style="font-size:12px;color:#94A3B8">{html.escape(data["ticket_uuid"])}</div>
    </div>

    {thank_you_html}

    <div class="card">
      <div class="plate">{html.escape(data["vehicle_number"])}</div>
      <div style="color:#CBD5E1;font-size:14px;margin-top:2px">{html.escape(data["brand"])} {html.escape(data["model"])} • {html.escape(data["color"])}</div>
      <div id="statusLabel" class="status-pill">{html.escape(data["status_label"])}</div>

      <div class="grid">
        <div class="info-box"><div class="info-label">Customer</div><div class="info-val">{html.escape(data["customer_name"])}</div></div>
        <div class="info-box"><div class="info-label">Check-In Time</div><div class="info-val">{html.escape(data["check_in_time"])}</div></div>
        <div class="info-box"><div class="info-label">Zone &amp; Floor</div><div class="info-val">{html.escape(data["parking_zone"])} • {html.escape(data["parking_floor"])}</div></div>
        <div class="info-box"><div class="info-label">Parking Slot</div><div class="info-val" style="color:#38BDF8">{html.escape(data["parking_slot"])}</div></div>
        <div class="info-box"><div class="info-label">Payment ({pay_badge})</div><div class="info-val">INR {pay["total_amount"]:.2f} <a href="{html.escape(pay["receipt_url"])}" style="color:#38BDF8;font-size:11px">[Slip]</a></div></div>
        <div class="info-box"><div class="info-label">Valet Support</div><div class="info-val">{html.escape(data["valet_contact"])}</div></div>
      </div>

      <div style="margin-top:12px;font-size:11.5px;color:#94A3B8">
        Security Note: Handover uses a live 6-digit OTP sent to your registered phone when your vehicle arrives at the exit gate.
      </div>
    </div>

    <div class="card">
      <h3 class="section-title">WHERE IS MY CAR?</h3>
      {gps_block}
      {steps_html}
    </div>

    {"" if is_completed else f'''
    <div class="card">
      <button id="requestBtn" class="cta-btn" {"disabled" if not data["can_request_car"] else ""} onclick="requestCar()">
        {"REQUEST MY CAR" if data["can_request_car"] else html.escape(data["status_label"].upper())}
      </button>
      <div id="feedback" class="feedback">{html.escape(eta_line)}</div>
    </div>
    '''}

    <div class="card">
      <h3 class="section-title">Before Parking Photographs</h3>
      {before_html}
      <h3 class="section-title" style="margin-top:16px">After Handover Photographs</h3>
      {after_html}
    </div>

    <div style="text-align:center;font-size:11.5px;color:#64748B">
      No app required • Private Token Ticket • {html.escape(data["company_name"])}
    </div>
  </div>

  <script>
    const ticketToken = {repr(token)};
    let selectedRating = {int(data["customer_rating"] or 5)};

    function setRating(n) {{
      selectedRating = n;
      document.querySelectorAll('.star-btn').forEach((b, idx) => {{
        b.classList.toggle('active', (idx + 1) <= n);
      }});
    }}

    async function submitFeedback() {{
      const fbStatus = document.getElementById('fbStatus');
      const txt = document.getElementById('fbText').value;
      const res = await fetch(`/api/public/tickets/${{ticketToken}}/feedback`, {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{ rating: selectedRating, feedback: txt }})
      }});
      const d = await res.json();
      fbStatus.textContent = res.ok ? d.message : (d.detail || 'Error submitting feedback');
    }}

    async function refreshStatus() {{
      try {{
        const r = await fetch(`/api/public/tickets/${{ticketToken}}`);
        if (!r.ok) return;
        const d = await r.json();
        document.getElementById('statusLabel').textContent = d.status_label;
        const btn = document.getElementById('requestBtn');
        const fb = document.getElementById('feedback');
        if (btn && fb) {{
          if (d.can_request_car) {{
            btn.disabled = false;
            btn.textContent = 'REQUEST MY CAR';
          }} else {{
            btn.disabled = true;
            btn.textContent = d.status_label.toUpperCase();
            if (d.status === 'completed') {{
              window.location.reload();
              return;
            }}
            if (d.status_stage === 'ready') {{
              fb.textContent = 'Your vehicle is READY at the Exit Gate! Share your OTP with valet staff.';
            }} else if (d.estimated_wait_time_mins != null) {{
              fb.textContent = `Your vehicle will be ready at the exit gate in approximately ${{d.estimated_wait_time_mins}} minutes (estimate).`;
            }}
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
        const res = await fetch(`/api/public/tickets/${{ticketToken}}/request-car`, {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }}
        }});
        const payload = await res.json();
        fb.textContent = res.ok ? payload.message : (payload.detail || 'Could not request vehicle.');
        await refreshStatus();
      }} catch (_) {{
        fb.textContent = 'Network error. Please retry.';
        btn.disabled = false;
        btn.textContent = 'REQUEST MY CAR';
      }}
    }}

    setInterval(refreshStatus, 4000);
  </script>
</body>
</html>"""
    return HTMLResponse(content=html_page)


@router.get("/receipt/{token}", response_class=HTMLResponse)
def render_public_receipt_page(token: str, request: Request, db: Session = Depends(get_db)):
    """Printable/downloadable Customer Payment Slip & QR Receipt."""
    try:
        ticket = _get_ticket_by_token(db, token)
    except HTTPException:
        return HTMLResponse("<h3>Receipt not found</h3>", status_code=404)

    data = _serialize_public_ticket(db, ticket, str(request.base_url))
    pay = data["payment"]
    ticket_url = f"{str(request.base_url).rstrip('/')}/ticket/{token}"
    qr_b64 = generate_ticket_qr_base64(ticket_url, ticket.ticket_uuid)

    return HTMLResponse(f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Receipt {html.escape(pay["receipt_number"])}</title>
  <style>
    body {{ font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; background:#F1F5F9; color:#0F172A; margin:0; padding:20px; }}
    .slip {{ max-width:460px; margin:0 auto; background:#fff; border:1px solid #CBD5E1; border-radius:16px; padding:24px; box-shadow:0 8px 24px rgba(15,23,42,.08); }}
    .hdr {{ display:flex; justify-content:space-between; align-items:center; border-bottom:2px dashed #E2E8F0; padding-bottom:14px; margin-bottom:14px; }}
    .logo {{ font-size:18px; font-weight:900; color:#1E40AF; }}
    .badge {{ padding:4px 10px; border-radius:999px; font-size:11px; font-weight:800; background:#DBEAFE; color:#1D4ED8; }}
    .row {{ display:flex; justify-content:space-between; font-size:13px; padding:6px 0; border-bottom:1px solid #F1F5F9; }}
    .total {{ font-size:16px; font-weight:900; border-top:2px solid #0F172A; margin-top:8px; padding-top:10px; }}
    .print-btn {{ width:100%; margin-top:16px; padding:12px; background:#0F172A; color:#fff; border:none; border-radius:10px; font-weight:700; cursor:pointer; }}
    @media print {{ .print-btn {{ display:none; }} body {{ background:#fff; padding:0; }} }}
  </style>
</head>
<body>
  <div class="slip">
    <div class="hdr">
      <div><div class="logo">{html.escape(settings.COMPANY_NAME)}</div><div style="font-size:11px;color:#64748B">Official Parking &amp; Payment Slip</div></div>
      <span class="badge">{html.escape(str(pay["payment_status"]).upper())}</span>
    </div>
    <div class="row"><span>Receipt No</span><strong>{html.escape(pay["receipt_number"])}</strong></div>
    <div class="row"><span>Ticket ID</span><strong>{html.escape(data["ticket_uuid"])}</strong></div>
    <div class="row"><span>Customer</span><strong>{html.escape(data["customer_name"])}</strong></div>
    <div class="row"><span>Vehicle</span><strong>{html.escape(data["vehicle_number"])} ({html.escape(data["brand"])} {html.escape(data["model"])})</strong></div>
    <div class="row"><span>Location</span><strong>{html.escape(data["parking_zone"])} • {html.escape(data["parking_slot"])}</strong></div>
    <div class="row"><span>Check-In</span><span>{html.escape(data["check_in_time"])}</span></div>
    <div class="row"><span>Base Valet Fee</span><span>INR {pay["amount"]:.2f}</span></div>
    <div class="row"><span>Tax / GST ({settings.VALET_TAX_RATE_PCT:.0f}%)</span><span>INR {pay["tax_amount"]:.2f}</span></div>
    <div class="row total"><span>Total Payable</span><span>INR {pay["total_amount"]:.2f}</span></div>
    <div style="text-align:center;margin-top:16px">
      <img src="{qr_b64}" alt="Ticket QR" style="width:140px;height:140px" />
      <div style="font-size:11px;color:#64748B;margin-top:4px">Scan to open live digital ticket</div>
    </div>
    <button class="print-btn" onclick="window.print()">Download / Print Receipt (PDF)</button>
  </div>
</body>
</html>""")
