from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import (
    RetrievalRequest, ValetTicket, ValetStaff, HandoverRecord, PredictionResult
)
from app.schemas.schemas import RetrievalRequestCreate, RetrievalRequestOut, HandoverRequest, HandoverOut
from app.core.security import require_roles
from app.ai_models.retrieval_prediction.retrieval_prediction import RetrievalPredictor
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/retrieval", tags=["Vehicle Retrieval Queue & Handover"])
predictor = RetrievalPredictor()


def _serialize_retrieval(req: RetrievalRequest) -> RetrievalRequestOut:
    t = req.ticket
    v = t.vehicle if t else None
    s = t.parking_slot if t else None
    return RetrievalRequestOut(
        id=req.id,
        ticket_id=req.ticket_id,
        customer_id=req.customer_id,
        requester_phone=req.requester_phone or (t.customer_phone if t else None),
        assigned_staff_id=req.assigned_staff_id,
        requested_at=req.requested_at,
        accepted_at=req.accepted_at,
        ready_at=req.ready_at,
        delivered_at=req.delivered_at,
        estimated_retrieval_mins=req.estimated_retrieval_mins,
        actual_retrieval_mins=req.actual_retrieval_mins,
        priority_score=req.priority_score,
        priority_level=req.priority_level,
        status=req.status,
        customer_notes=req.customer_notes,
        ticket_uuid=t.ticket_uuid if t else None,
        license_plate=v.license_plate if v else None,
        vehicle_brand_model=f"{v.make} {v.model}" if v else None,
        vehicle_color=v.color if v else None,
        customer_name=t.customer_name if t else None,
        customer_phone=t.customer_phone if t else None,
        slot_number=s.slot_number if s else "Unassigned",
        floor_level=s.floor_level if s else "—",
        zone_code=s.section if s else "—",
        pin_code=t.pin_code if t else None,
    )


@router.post("/request", response_model=RetrievalRequestOut, status_code=status.HTTP_201_CREATED)
def request_vehicle_retrieval(
    payload: RetrievalRequestCreate,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Staff initiates or logs a retrieval request manually if needed."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == payload.ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    if ticket.status == "completed":
        raise HTTPException(status_code=400, detail="This ticket has already been completed.")

    existing_req = db.query(RetrievalRequest).filter(RetrievalRequest.ticket_id == ticket.id).first()
    if existing_req:
        raise HTTPException(
            status_code=409,
            detail=f"Pickup request already exists (status: {existing_req.status}).",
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

    retrieval_req = RetrievalRequest(
        ticket_id=ticket.id,
        customer_id=ticket.customer_id,
        requester_phone=ticket.customer_phone,
        requested_at=now,
        estimated_retrieval_mins=pred_result["predicted_duration_minutes"],
        priority_score=pred_result["priority_score"],
        priority_level=pred_result["priority_recommendation"],
        status="queued",
        customer_notes=payload.customer_notes,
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

    NotificationService.log_activity(
        db,
        action="RETRIEVAL_DISPATCH_QUEUED",
        user_id=int(current_user["sub"]),
        entity_type="retrieval_request",
        entity_id=retrieval_req.id,
        details=f"Retrieval queued for vehicle {ticket.vehicle.license_plate}.",
    )

    return _serialize_retrieval(retrieval_req)


@router.get("/queue", response_model=List[RetrievalRequestOut])
def get_retrieval_queue(
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Returns active retrieval queue enriched with vehicle plate and slot info."""
    rows = (
        db.query(RetrievalRequest)
        .filter(RetrievalRequest.status.in_(["queued", "assigned", "preparing", "fetching", "ready"]))
        .order_by(RetrievalRequest.priority_score.desc(), RetrievalRequest.requested_at.asc())
        .all()
    )
    return [_serialize_retrieval(r) for r in rows]


@router.put("/{request_id}/status")
def update_retrieval_status(
    request_id: int,
    new_status: str,  # preparing (or assigned/fetching), ready, delivered
    staff_id: Optional[int] = None,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Updates vehicle retrieval stage: Accept/Preparing -> Ready for Pickup."""
    req = db.query(RetrievalRequest).filter(RetrievalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Retrieval request not found.")

    target = new_status.lower().strip()
    now = datetime.now(timezone.utc)
    user_id = int(current_user["sub"])

    if not staff_id:
        sp = db.query(ValetStaff).filter(ValetStaff.user_id == user_id).first()
        if sp:
            staff_id = sp.id

    if staff_id:
        req.assigned_staff_id = staff_id

    ticket = req.ticket
    if target in ("assigned", "fetching", "preparing"):
        req.status = "preparing"
        req.accepted_at = req.accepted_at or now
        ticket.status = "in_retrieval"
        ticket.preparing_at = ticket.preparing_at or now
        action_name = "RETRIEVAL_PREPARING"
    elif target == "ready":
        req.status = "ready"
        req.ready_at = now
        ticket.status = "ready_for_pickup"
        ticket.ready_at = now
        action_name = "VEHICLE_READY_FOR_PICKUP"
    elif target == "delivered":
        req.status = "delivered"
        req.delivered_at = now
        ticket.status = "completed"
        ticket.check_out_time = now
        if ticket.parking_slot:
            ticket.parking_slot.status = "available"
        req_time = req.requested_at.replace(tzinfo=timezone.utc) if req.requested_at.tzinfo is None else req.requested_at
        req.actual_retrieval_mins = round((now - req_time).total_seconds() / 60.0, 1)
        action_name = "VEHICLE_HANDED_OVER"
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported status '{new_status}'.")

    db.commit()
    NotificationService.log_activity(
        db,
        action=action_name,
        user_id=user_id,
        entity_type="valet_ticket",
        entity_id=ticket.id,
        details=f"Ticket {ticket.ticket_uuid} updated to {req.status}.",
    )
    return {"message": f"Retrieval status updated to {req.status}.", "status": req.status, "ticket_status": ticket.status}


@router.post("/{request_id}/handover", response_model=HandoverOut)
def verify_and_complete_handover(
    request_id: int,
    payload: HandoverRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Verifies customer PIN, last 4 phone digits, or ticket QR UUID before handover,
    marks vehicle as Handed Over, automatically releases the parking slot, and saves HandoverRecord.
    """
    req = db.query(RetrievalRequest).filter(RetrievalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Retrieval request not found.")
    return _perform_verified_handover(req.ticket, req, payload, current_user, db)


@router.post("/ticket/{ticket_id}/handover", response_model=HandoverOut)
def direct_ticket_handover(
    ticket_id: int,
    payload: HandoverRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Allows verified handover directly from a parked/ready ticket even if walk-in customer arrived at desk directly."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    req = db.query(RetrievalRequest).filter(RetrievalRequest.ticket_id == ticket.id).first()
    return _perform_verified_handover(ticket, req, payload, current_user, db)


def _perform_verified_handover(
    ticket: ValetTicket,
    req: Optional[RetrievalRequest],
    payload: HandoverRequest,
    current_user: dict,
    db: Session,
) -> HandoverRecord:
    if ticket.status == "completed" and ticket.handover_record:
        raise HTTPException(status_code=400, detail="Vehicle has already been handed over.")

    method = (payload.verification_method or "pin").lower().strip()
    code = (payload.verified_code or "").strip()

    if not code:
        raise HTTPException(status_code=400, detail="Verification code is required before handover.")

    verified = False
    if method == "pin":
        verified = code == (ticket.pin_code or "")
    elif method == "phone_last4":
        digits = "".join(c for c in (ticket.customer_phone or "") if c.isdigit())
        verified = len(digits) >= 4 and code == digits[-4:]
    elif method == "qr":
        verified = code.upper() in (ticket.ticket_uuid.upper(), (ticket.qr_code_token or "").upper())

    if not verified:
        raise HTTPException(
            status_code=400,
            detail="Verification failed! PIN / code does not match customer's digital ticket.",
        )

    now = datetime.now(timezone.utc)
    user_id = int(current_user["sub"])
    staff_prof = db.query(ValetStaff).filter(ValetStaff.user_id == user_id).first()

    released_slot_num = None
    if ticket.parking_slot:
        released_slot_num = ticket.parking_slot.slot_number
        ticket.parking_slot.status = "available"

    ticket.status = "completed"
    ticket.check_out_time = now
    ticket.payment_status = "paid"

    if req:
        req.status = "delivered"
        req.delivered_at = now
        req_time = req.requested_at.replace(tzinfo=timezone.utc) if req.requested_at.tzinfo is None else req.requested_at
        req.actual_retrieval_mins = round(max(0.5, (now - req_time).total_seconds() / 60.0), 1)

    if staff_prof:
        staff_prof.total_retrievals = (staff_prof.total_retrievals or 0) + 1

    checkin_t = ticket.check_in_time or ticket.created_at or now
    if checkin_t.tzinfo is None:
        checkin_t = checkin_t.replace(tzinfo=timezone.utc)
    total_mins = round(max(1.0, (now - checkin_t).total_seconds() / 60.0), 1)

    handover = HandoverRecord(
        ticket_id=ticket.id,
        vehicle_id=ticket.vehicle_id,
        customer_name=ticket.customer_name or "Valet Guest",
        customer_phone=ticket.customer_phone,
        staff_id=staff_prof.id if staff_prof else ticket.staff_id,
        verified_by_user_id=user_id,
        verification_method=method,
        verified_code=code,
        released_slot_number=released_slot_num,
        checkin_time=checkin_t,
        handover_time=now,
        total_duration_minutes=total_mins,
        notes=payload.notes or f"Verified via {method.upper()} and handed over.",
        created_at=now,
    )
    db.add(handover)
    db.commit()
    db.refresh(handover)

    plate = ticket.vehicle.license_plate if ticket.vehicle else ticket.ticket_uuid
    NotificationService.log_activity(
        db,
        action="VEHICLE_HANDED_OVER",
        user_id=user_id,
        entity_type="handover_record",
        entity_id=handover.id,
        details=f"Verified & handed over {plate} ({ticket.ticket_uuid}). Slot {released_slot_num or 'N/A'} released.",
    )
    return handover
