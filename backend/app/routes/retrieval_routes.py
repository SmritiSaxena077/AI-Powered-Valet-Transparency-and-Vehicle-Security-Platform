import hashlib
import hmac
import secrets
from typing import List, Optional
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import (
    RetrievalRequest, ValetTicket, ValetStaff, HandoverRecord, PredictionResult, OtpVerification
)
from app.schemas.schemas import (
    RetrievalRequestCreate, RetrievalRequestOut, HandoverOut,
    OtpVerifyHandoverRequest, OtpVerifyOnlyRequest, ConfirmHandoverRequest,
    OtpVerifyOnlyResponse, ManagementFallbackHandoverRequest
)
from app.core.config import settings
from app.core.security import require_roles
from app.services.eta_service import estimate_retrieval_eta
from app.services.messaging_service import MessagingService
from app.services.notification_service import NotificationService
from app.services.otp_service import (
    hash_otp, create_pickup_otp, verify_otp_for_ticket, consume_verified_otp_atomically
)

router = APIRouter(prefix="/api/retrieval", tags=["Vehicle Retrieval Queue & OTP Handover"])

STAGE_LABELS = {
    "queued": "Request Received",
    "locating": "Locating Vehicle",
    "assigned": "Locating Vehicle",
    "preparing": "Vehicle Being Retrieved",
    "fetching": "On The Way To Exit",
    "on_the_way": "On The Way To Exit",
    "ready": "Ready At Exit Gate",
    "delivered": "Handed Over",
}


def _hash_otp(otp: str, salt: str, ticket_id: int = 0) -> str:
    return hash_otp(otp, salt, ticket_id)


def _mask_phone(phone: Optional[str]) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) <= 4:
        return "******"
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def _serialize_retrieval(req: RetrievalRequest, db: Optional[Session] = None) -> RetrievalRequestOut:
    t = req.ticket
    v = t.vehicle if t else None
    s = t.parking_slot if t else None
    eta = req.estimated_retrieval_mins
    if db is not None and t and req.status != "delivered":
        try:
            eta = estimate_retrieval_eta(db, t)["estimated_mins"]
            req.estimated_retrieval_mins = eta
            t.estimated_wait_time_mins = eta
        except Exception:
            pass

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
        estimated_retrieval_mins=eta,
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
        pin_code=None,  # Never expose verification secrets on retrieval cards
    )


@router.post("/request", response_model=RetrievalRequestOut, status_code=status.HTTP_201_CREATED)
def request_vehicle_retrieval(
    payload: RetrievalRequestCreate,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Staff initiates a retrieval request manually if customer asks at desk."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == payload.ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if ticket.status == "completed":
        raise HTTPException(status_code=400, detail="This ticket has already been completed.")

    existing_req = db.query(RetrievalRequest).filter(RetrievalRequest.ticket_id == ticket.id).first()
    if existing_req:
        raise HTTPException(status_code=409, detail=f"Pickup request already exists (status: {existing_req.status}).")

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
        customer_notes=payload.customer_notes,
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
    NotificationService.log_activity(
        db,
        action="RETRIEVAL_REQUESTED",
        user_id=int(current_user["sub"]),
        entity_type="retrieval_request",
        entity_id=retrieval_req.id,
        details=f"Retrieval queued for {plate} (ETA ~{eta_info['estimated_mins']} min).",
    )
    return _serialize_retrieval(retrieval_req, db=db)


@router.get("/queue", response_model=List[RetrievalRequestOut])
def get_retrieval_queue(
    include_delivered: bool = False,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Live incoming retrieval queue for Valet Staff & Management with recalculated dynamic ETAs."""
    query = db.query(RetrievalRequest)
    if not include_delivered:
        query = query.filter(RetrievalRequest.status != "delivered")
    rows = query.order_by(RetrievalRequest.priority_score.desc(), RetrievalRequest.requested_at.asc()).all()
    out = [_serialize_retrieval(r, db=db) for r in rows]
    db.commit()
    return out


@router.put("/{request_id}/status")
def update_retrieval_status(
    request_id: int,
    new_status: str,
    staff_id: Optional[int] = None,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Updates vehicle retrieval progress through customer-visible stages:
    queued -> locating -> preparing -> on_the_way -> ready
    (Completed handover is intentionally blocked here and MUST go through OTP verification.)
    """
    req = db.query(RetrievalRequest).filter(RetrievalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Retrieval request not found.")

    target = new_status.lower().strip()
    if target == "delivered":
        raise HTTPException(
            status_code=400,
            detail="Handover requires OTP verification. Use Initiate Handover -> Verify OTP.",
        )

    now = datetime.now(timezone.utc)
    user_id = int(current_user["sub"])
    if not staff_id:
        sp = db.query(ValetStaff).filter(ValetStaff.user_id == user_id).first()
        if sp:
            staff_id = sp.id
    if staff_id:
        req.assigned_staff_id = staff_id

    ticket = req.ticket
    if target == "locating":
        req.status = "locating"
        req.accepted_at = req.accepted_at or now
        ticket.status = "in_retrieval"
        ticket.preparing_at = ticket.preparing_at or now
        action_name = "RETRIEVAL_LOCATING"
    elif target in ("assigned", "preparing"):
        req.status = "preparing"
        req.accepted_at = req.accepted_at or now
        ticket.status = "in_retrieval"
        ticket.preparing_at = ticket.preparing_at or now
        action_name = "RETRIEVAL_PREPARING"
    elif target in ("fetching", "on_the_way"):
        req.status = "on_the_way"
        req.accepted_at = req.accepted_at or now
        ticket.status = "in_retrieval"
        action_name = "RETRIEVAL_ON_THE_WAY"
    elif target == "ready":
        req.status = "ready"
        req.ready_at = now
        ticket.status = "ready_for_pickup"
        ticket.ready_at = now
        action_name = "VEHICLE_READY_FOR_PICKUP"
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported status '{new_status}'.")

    eta_info = estimate_retrieval_eta(db, ticket)
    req.estimated_retrieval_mins = 0.0 if target == "ready" else eta_info["estimated_mins"]
    ticket.estimated_wait_time_mins = req.estimated_retrieval_mins
    db.commit()

    NotificationService.log_activity(
        db,
        action=action_name,
        user_id=user_id,
        entity_type="valet_ticket",
        entity_id=ticket.id,
        details=f"Ticket {ticket.ticket_uuid} updated to {STAGE_LABELS.get(req.status, req.status)}.",
    )
    return {
        "message": f"Status updated to {STAGE_LABELS.get(req.status, req.status)}.",
        "status": req.status,
        "ticket_status": ticket.status,
        "estimated_retrieval_mins": req.estimated_retrieval_mins,
    }


def _finalize_verified_handover(
    db: Session,
    ticket: ValetTicket,
    req: Optional[RetrievalRequest],
    user_id: int,
    method: str,
    otp_record: Optional[OtpVerification],
    notes: Optional[str],
) -> HandoverRecord:
    if ticket.status == "completed" and ticket.handover_record:
        raise HTTPException(status_code=400, detail="Vehicle has already been handed over.")

    now = datetime.now(timezone.utc)
    staff_prof = db.query(ValetStaff).filter(ValetStaff.user_id == user_id).first()

    released_slot_num = None
    if ticket.parking_slot:
        released_slot_num = ticket.parking_slot.slot_number
        ticket.parking_slot.status = "available"

    ticket.status = "completed"
    ticket.check_out_time = now
    ticket.handover_otp_verified = True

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
        valet_employee_id=staff_prof.employee_code if staff_prof else None,
        verified_by_user_id=user_id,
        otp_id=otp_record.id if otp_record else None,
        otp_verified=True,
        handover_status="completed",
        verification_method=method,
        verified_code="OTP-VERIFIED" if method == "otp" else "MGMT-FALLBACK",
        released_slot_number=released_slot_num,
        checkin_time=checkin_t,
        otp_verified_at=otp_record.verified_at if (otp_record and otp_record.verified_at) else now,
        handover_time=now,
        total_duration_minutes=total_mins,
        notes=notes or f"Verified via {method.upper()} and handed over cleanly.",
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
        details=f"Verified via {method} & handed over {plate} ({ticket.ticket_uuid}). Slot {released_slot_num or 'N/A'} released.",
    )
    return handover


@router.post("/ticket/{ticket_id}/initiate-handover")
def initiate_handover_otp(
    ticket_id: int,
    channel: str = Query("sms", pattern="^(sms|whatsapp)$"),
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Step 4-6 of Handover Security:
    Generates a cryptographically random 6-digit OTP, stores ONLY its SHA-256 salted hash
    with expiry and attempt limits, and dispatches it to the customer's registered phone.
    NEVER returns the plaintext OTP in the staff API response.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if ticket.status == "completed":
        raise HTTPException(status_code=400, detail="Vehicle has already been handed over.")
    if not ticket.customer_phone:
        raise HTTPException(status_code=400, detail="Customer phone number missing; use Management fallback if verified in person.")

    req = db.query(RetrievalRequest).filter(RetrievalRequest.ticket_id == ticket.id).first()
    if not req:
        raise HTTPException(
            status_code=400,
            detail="Vehicle must have an active pickup request before generating a handover OTP.",
        )

    # Preserve existing active QR digital-ticket OTP if Twilio gateway isn't configured
    sms_ready = bool(
        settings.TWILIO_ACCOUNT_SID
        and settings.TWILIO_AUTH_TOKEN
        and (
            (channel == "sms" and settings.TWILIO_SMS_FROM)
            or (channel == "whatsapp" and settings.TWILIO_WHATSAPP_FROM)
        )
        and settings.SMS_PROVIDER != "dev_fallback"
    )
    existing_active = (
        db.query(OtpVerification)
        .filter(OtpVerification.ticket_id == ticket.id, OtpVerification.status == "active")
        .order_by(OtpVerification.created_at.desc())
        .first()
    )
    if existing_active and not sms_ready:
        exp_dt = (
            existing_active.expires_at.replace(tzinfo=timezone.utc)
            if existing_active.expires_at.tzinfo is None
            else existing_active.expires_at
        )
        if datetime.now(timezone.utc) <= exp_dt:
            return {
                "otp_request_id": existing_active.id,
                "ticket_id": ticket.id,
                "ticket_uuid": ticket.ticket_uuid,
                "masked_phone": _mask_phone(ticket.customer_phone),
                "delivery_channel": existing_active.delivery_channel,
                "delivery_status": existing_active.delivery_status,
                "sms_configured": False,
                "expires_at": exp_dt.isoformat(),
                "max_attempts": existing_active.max_attempts,
                "message": "Active 6-digit OTP is already displayed on the customer's Digital Parking Ticket.",
            }

    # Cryptographically random 6-digit OTP stored ONLY as keyed HMAC-SHA256 hash
    otp_row, otp_code = create_pickup_otp(db, ticket, req, channel=channel, delivery_status="pending")
    msg_res = MessagingService.send_otp_message(
        db, ticket, otp_code, channel=channel, user_id=int(current_user["sub"])
    )
    otp_row.delivery_status = msg_res["delivery_status"]
    db.commit()
    db.refresh(otp_row)

    return {
        "otp_request_id": otp_row.id,
        "ticket_id": ticket.id,
        "ticket_uuid": ticket.ticket_uuid,
        "masked_phone": _mask_phone(ticket.customer_phone),
        "delivery_channel": channel,
        "delivery_status": msg_res["delivery_status"],
        "sms_configured": msg_res["configured"],
        "expires_at": otp_row.expires_at.isoformat(),
        "max_attempts": otp_row.max_attempts,
        "message": (
            f"Security OTP dispatched to {_mask_phone(ticket.customer_phone)} and customer's digital ticket."
            if msg_res["delivery_status"] == "sent"
            else "Security OTP generated. Ask the customer for the 6-digit OTP shown on their digital parking ticket."
        ),
    }


@router.post("/ticket/{ticket_id}/verify-otp", response_model=OtpVerifyOnlyResponse)
def verify_handover_otp_only(
    ticket_id: int,
    payload: OtpVerifyOnlyRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Step 1 of Two-Step Atomic Handover:
    Validates all 6 OTP rules cleanly (correct ticket, active session, not expired, not used,
    active pickup request, authorized staff). Enables Confirm Final Handover on success WITHOUT
    prematurely completing handover.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    otp_row = verify_otp_for_ticket(
        db=db,
        ticket=ticket,
        otp_code=payload.otp_code,
        staff_user_id=int(current_user["sub"]),
        consume_immediately=False,
    )
    return OtpVerifyOnlyResponse(
        verified=True,
        message="OTP VERIFIED SUCCESSFULLY",
        ticket_id=ticket.id,
        ticket_uuid=ticket.ticket_uuid,
        otp_verification_id=otp_row.id,
        verified_at=otp_row.verified_at or datetime.now(timezone.utc),
    )


@router.post("/ticket/{ticket_id}/confirm-handover", response_model=HandoverOut)
def confirm_final_handover(
    ticket_id: int,
    payload: ConfirmHandoverRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Step 2 of Two-Step Atomic Handover:
    Requires prior verified OTP, atomically transitions OTP status='verified' -> 'used'
    with used_at timestamp, creates HandoverRecord, marks ticket Handed Over, and frees slot.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if ticket.status == "completed" and ticket.handover_record:
        raise HTTPException(status_code=400, detail="Vehicle has already been handed over.")

    req = (
        db.query(RetrievalRequest)
        .filter(RetrievalRequest.ticket_id == ticket.id, RetrievalRequest.status != "delivered")
        .first()
    )
    if not req:
        raise HTTPException(status_code=400, detail="No active pickup request for this vehicle.")

    user_id = int(current_user["sub"])
    otp_row = consume_verified_otp_atomically(db, ticket, user_id)
    return _finalize_verified_handover(
        db=db,
        ticket=ticket,
        req=req,
        user_id=user_id,
        method="otp",
        otp_record=otp_row,
        notes=payload.notes,
    )


@router.post("/ticket/{ticket_id}/verify-handover", response_model=HandoverOut)
def verify_otp_and_handover(
    ticket_id: int,
    payload: OtpVerifyHandoverRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Atomic single-call verify & complete handover endpoint (enforces all 6 validation rules).
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    user_id = int(current_user["sub"])

    otp_row = verify_otp_for_ticket(
        db=db,
        ticket=ticket,
        otp_code=payload.otp_code,
        staff_user_id=user_id,
        consume_immediately=True,
    )
    req = db.query(RetrievalRequest).filter(RetrievalRequest.ticket_id == ticket.id).first()
    return _finalize_verified_handover(
        db=db,
        ticket=ticket,
        req=req,
        user_id=user_id,
        method="otp",
        otp_record=otp_row,
        notes=payload.notes,
    )


@router.post("/ticket/{ticket_id}/management-fallback-otp", response_model=HandoverOut)
def management_fallback_handover(
    ticket_id: int,
    payload: ManagementFallbackHandoverRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """
    Management-only secure fallback when SMS OTP delivery fails, requiring an audited reason.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    now = datetime.now(timezone.utc)
    admin_id = int(current_user["sub"])
    otp_row = (
        db.query(OtpVerification)
        .filter(OtpVerification.ticket_id == ticket.id)
        .order_by(OtpVerification.created_at.desc())
        .first()
    )
    if not otp_row:
        otp_row = OtpVerification(
            ticket_id=ticket.id,
            otp_hash="MANAGEMENT_FALLBACK",
            salt="none",
            expires_at=now,
            status="fallback_used",
            delivery_channel="management_override",
            delivery_status="fallback_approved",
            fallback_approved_by=admin_id,
            fallback_reason=payload.reason.strip(),
            verified_by_user_id=admin_id,
            verified_at=now,
            created_at=now,
        )
        db.add(otp_row)
    else:
        otp_row.status = "fallback_used"
        otp_row.fallback_approved_by = admin_id
        otp_row.fallback_reason = payload.reason.strip()
        otp_row.verified_by_user_id = admin_id
        otp_row.verified_at = now
    db.commit()
    db.refresh(otp_row)

    NotificationService.log_activity(
        db,
        action="HANDOVER_MANAGEMENT_FALLBACK",
        user_id=admin_id,
        entity_type="valet_ticket",
        entity_id=ticket.id,
        details=f"Super Admin approved OTP handover fallback for {ticket.ticket_uuid}. Reason: {payload.reason.strip()}",
    )

    req = db.query(RetrievalRequest).filter(RetrievalRequest.ticket_id == ticket.id).first()
    return _finalize_verified_handover(
        db=db,
        ticket=ticket,
        req=req,
        user_id=admin_id,
        method="management_fallback",
        otp_record=otp_row,
        notes=f"Management Fallback: {payload.reason.strip()}. {payload.notes or ''}".strip(),
    )
