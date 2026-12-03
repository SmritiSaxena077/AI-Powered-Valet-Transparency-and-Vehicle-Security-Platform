import uuid
import secrets
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import (
    ValetTicket, Vehicle, ParkingSlot, ValetStaff, Customer
)
from app.schemas.schemas import (
    TicketCreate, TicketOut, TicketStatusUpdate, TicketAssignSlot,
    StaffVehicleRegisterRequest, SendTicketRequest
)
from app.core.config import settings
from app.core.security import require_roles
from app.utils.qr_generator import generate_ticket_qr_base64
from app.services.notification_service import NotificationService
from app.services.messaging_service import MessagingService
from app.routes.payment_routes import ensure_ticket_payment_record

router = APIRouter(prefix="/api/tickets", tags=["Valet Tickets"])


@router.post("/register-vehicle", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def staff_register_vehicle(
    payload: StaffVehicleRegisterRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Valet Staff registers a walk-in customer & vehicle, assigns an available parking slot,
    records check-in time, and generates a unique digital parking ticket.
    """
    user_id = int(current_user["sub"])
    clean_plate = payload.license_plate.strip().upper()
    clean_phone = payload.customer_phone.strip()
    clean_name = payload.customer_name.strip()

    # Check if this vehicle already has an active open ticket
    existing_vehicle = db.query(Vehicle).filter(Vehicle.license_plate == clean_plate).first()
    if existing_vehicle:
        open_ticket = (
            db.query(ValetTicket)
            .filter(
                ValetTicket.vehicle_id == existing_vehicle.id,
                ValetTicket.status != "completed",
            )
            .first()
        )
        if open_ticket:
            raise HTTPException(
                status_code=400,
                detail=f"Vehicle {clean_plate} already has an active ticket ({open_ticket.ticket_uuid}).",
            )

    # Validate selected parking slot
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == payload.slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Selected parking slot not found.")
    if slot.status != "available":
        raise HTTPException(
            status_code=400,
            detail=f"Slot {slot.slot_number} is currently {slot.status}. Choose an available slot.",
        )

    # Create or update Customer record (walk-in, no app required)
    customer = db.query(Customer).filter(Customer.phone == clean_phone).first()
    if not customer:
        customer = Customer(
            full_name=clean_name,
            phone=clean_phone,
            email=payload.customer_email,
        )
        db.add(customer)
        db.commit()
        db.refresh(customer)
    else:
        customer.full_name = clean_name
        db.commit()

    # Create or update Vehicle record
    if existing_vehicle:
        vehicle = existing_vehicle
        vehicle.owner_customer_id = customer.id
        vehicle.customer_name = clean_name
        vehicle.customer_phone = clean_phone
        vehicle.make = payload.brand.strip()
        vehicle.model = payload.model.strip()
        vehicle.color = payload.color.strip()
        vehicle.vehicle_type = payload.vehicle_type or "Sedan"
        if payload.notes:
            vehicle.notes = payload.notes
        db.commit()
        db.refresh(vehicle)
    else:
        vehicle = Vehicle(
            customer_id=user_id,
            owner_customer_id=customer.id,
            customer_name=clean_name,
            customer_phone=clean_phone,
            license_plate=clean_plate,
            make=payload.brand.strip(),
            model=payload.model.strip(),
            color=payload.color.strip(),
            vehicle_type=payload.vehicle_type or "Sedan",
            notes=payload.notes,
        )
        db.add(vehicle)
        db.commit()
        db.refresh(vehicle)

    # Find staff profile of logged-in attendant if exists
    staff_prof = db.query(ValetStaff).filter(ValetStaff.user_id == user_id).first()

    # Assign slot & generate unique ticket with unguessable public access token
    now = datetime.now(timezone.utc)
    slot.status = "occupied"
    t_uuid = f"TKT-{uuid.uuid4().hex[:8].upper()}"
    public_token = secrets.token_urlsafe(24)
    pin = str(secrets.randbelow(9000) + 1000)
    base_fee = float(settings.VALET_BASE_FEE_INR)
    tax_amt = round(base_fee * (settings.VALET_TAX_RATE_PCT / 100.0), 2)
    total_fee = round(base_fee + tax_amt, 2)

    new_ticket = ValetTicket(
        ticket_uuid=t_uuid,
        public_access_token=public_token,
        customer_id=user_id,
        walkin_customer_id=customer.id,
        customer_name=clean_name,
        customer_phone=clean_phone,
        vehicle_id=vehicle.id,
        staff_id=staff_prof.id if staff_prof else None,
        slot_id=slot.id,
        status="parked",
        check_in_time=now,
        parked_time=now,
        qr_code_token=f"QR-{t_uuid}",
        pin_code=pin,
        base_fee=base_fee,
        tax_amount=tax_amt,
        fee=total_fee,
        payment_status="pending",
        ticket_delivery_status="pending",
        notes=payload.notes or f"Registered by staff at Zone {slot.section} ({slot.floor_level}), Slot {slot.slot_number}",
        created_at=now,
    )
    db.add(new_ticket)
    db.commit()
    db.refresh(new_ticket)

    ensure_ticket_payment_record(db, new_ticket)

    NotificationService.log_activity(
        db,
        action="VEHICLE_REGISTERED_AND_PARKED",
        user_id=user_id,
        entity_type="valet_ticket",
        entity_id=new_ticket.id,
        details=f"Registered {clean_plate} ({vehicle.make} {vehicle.model}, {vehicle.color}) for {clean_name} at Slot {slot.slot_number}. Ticket: {t_uuid}",
    )

    return new_ticket


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_valet_ticket(
    payload: TicketCreate,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Legacy/utility ticket creation for Staff & Admin."""
    user_id = int(current_user["sub"])
    vehicle = None
    if payload.vehicle_id:
        vehicle = db.query(Vehicle).filter(Vehicle.id == payload.vehicle_id).first()
    elif payload.vehicle_plate:
        plate = payload.vehicle_plate.upper().strip()
        vehicle = db.query(Vehicle).filter(Vehicle.license_plate == plate).first()
        if not vehicle:
            vehicle = Vehicle(
                customer_name=payload.customer_name or "Walk-in Guest",
                customer_phone=payload.customer_phone,
                license_plate=plate,
                make=payload.vehicle_model.split()[0] if payload.vehicle_model else "Vehicle",
                model=payload.vehicle_model if payload.vehicle_model else "Custom Model",
                year=2024,
                color="Standard",
                vehicle_type="Sedan",
            )
            db.add(vehicle)
            db.commit()
            db.refresh(vehicle)

    if not vehicle:
        raise HTTPException(status_code=400, detail="Vehicle details or valid vehicle_id required.")

    duration = max(1.0, float(payload.duration_hours or 1.0))
    rate = float(payload.hourly_rate or 30.0)
    calculated_fee = round(duration * rate, 2)

    t_uuid = f"TKT-{uuid.uuid4().hex[:8].upper()}"
    pin = str(uuid.uuid4().int % 9000 + 1000)
    now = datetime.now(timezone.utc)

    new_ticket = ValetTicket(
        ticket_uuid=t_uuid,
        customer_name=payload.customer_name or vehicle.customer_name or "Valet Guest",
        customer_phone=payload.customer_phone or vehicle.customer_phone,
        vehicle_id=vehicle.id,
        status="requested",
        check_in_time=now,
        qr_code_token=f"QR-{t_uuid}",
        pin_code=pin,
        fee=calculated_fee,
        payment_status=payload.payment_status or "unpaid",
        notes=payload.notes,
        created_at=now,
    )
    db.add(new_ticket)
    db.commit()
    db.refresh(new_ticket)

    NotificationService.log_activity(
        db,
        action="TICKET_CREATED",
        user_id=user_id,
        entity_type="valet_ticket",
        entity_id=new_ticket.id,
        details=f"Valet ticket {t_uuid} created for vehicle {vehicle.license_plate}.",
    )
    return new_ticket


@router.get("", response_model=List[TicketOut])
def list_tickets(
    status_filter: Optional[str] = None,
    search: Optional[str] = Query(None),
    active_only: bool = Query(False),
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """List valet tickets for Staff & Management, supporting search by plate, ticket ID, or customer."""
    query = db.query(ValetTicket).outerjoin(Vehicle, ValetTicket.vehicle_id == Vehicle.id)

    if active_only:
        query = query.filter(ValetTicket.status != "completed")
    if status_filter:
        query = query.filter(ValetTicket.status == status_filter)
    if search and search.strip():
        q = f"%{search.strip()}%"
        query = query.filter(
            or_(
                ValetTicket.ticket_uuid.ilike(q),
                ValetTicket.customer_name.ilike(q),
                ValetTicket.customer_phone.ilike(q),
                Vehicle.license_plate.ilike(q),
                Vehicle.make.ilike(q),
                Vehicle.model.ilike(q),
            )
        )

    return query.order_by(ValetTicket.created_at.desc()).all()


@router.get("/history", response_model=List[TicketOut])
def get_parking_history(
    search: Optional[str] = Query(None),
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Complete parking and handover history for Staff & Management."""
    query = db.query(ValetTicket).outerjoin(Vehicle, ValetTicket.vehicle_id == Vehicle.id)
    if search and search.strip():
        q = f"%{search.strip()}%"
        query = query.filter(
            or_(
                ValetTicket.ticket_uuid.ilike(q),
                ValetTicket.customer_name.ilike(q),
                ValetTicket.customer_phone.ilike(q),
                Vehicle.license_plate.ilike(q),
            )
        )
    return query.order_by(ValetTicket.created_at.desc()).limit(200).all()


@router.get("/{ticket_identifier}", response_model=TicketOut)
def get_ticket_details(
    ticket_identifier: str,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve digital valet ticket details by UUID or numeric ID."""
    if ticket_identifier.isdigit():
        ticket = db.query(ValetTicket).filter(ValetTicket.id == int(ticket_identifier)).first()
    else:
        ticket = db.query(ValetTicket).filter(ValetTicket.ticket_uuid == ticket_identifier).first()

    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return ticket


@router.get("/{ticket_identifier}/qr")
def get_ticket_qr_code(
    ticket_identifier: str,
    request: Request,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Generates and returns base64 QR code and public browser URL for the digital ticket."""
    if ticket_identifier.isdigit():
        ticket = db.query(ValetTicket).filter(ValetTicket.id == int(ticket_identifier)).first()
    else:
        ticket = db.query(ValetTicket).filter(ValetTicket.ticket_uuid == ticket_identifier).first()

    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    token = ticket.public_access_token or ticket.ticket_uuid
    public_url = MessagingService.build_ticket_url(ticket)
    # QR encodes ONLY the secure unguessable digital ticket URL (never OTP, PIN, or phone)
    qr_base64 = generate_ticket_qr_base64(public_url)
    return {
        "ticket_uuid": ticket.ticket_uuid,
        "public_access_token": token,
        "qr_code_image": qr_base64,
        "verification_url": f"/ticket/{token}",
        "public_ticket_url": public_url,
    }


@router.post("/{ticket_id}/send-ticket")
def send_customer_digital_ticket(
    ticket_id: int,
    payload: SendTicketRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Sends the secure web-based digital parking ticket link to customer via SMS or WhatsApp."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    try:
        return MessagingService.send_digital_ticket(
            db=db,
            ticket=ticket,
            channel=payload.channel,
            recipient_phone=payload.phone,
            base_url=payload.base_url,
            user_id=int(current_user["sub"]),
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.put("/{ticket_id}/assign-slot", response_model=TicketOut)
def assign_parking_slot(
    ticket_id: int,
    payload: TicketAssignSlot,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Staff assigns or reassigns a parking slot to the ticket."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    slot = db.query(ParkingSlot).filter(ParkingSlot.id == payload.slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Parking slot not found.")

    if slot.status != "available" and ticket.slot_id != slot.id:
        raise HTTPException(status_code=400, detail=f"Slot {slot.slot_number} is currently {slot.status}.")

    if ticket.slot_id and ticket.slot_id != slot.id:
        prev_slot = db.query(ParkingSlot).filter(ParkingSlot.id == ticket.slot_id).first()
        if prev_slot:
            prev_slot.status = "available"

    slot.status = "occupied"
    ticket.slot_id = slot.id
    if payload.staff_id:
        ticket.staff_id = payload.staff_id
    ticket.status = "parked"
    ticket.parked_time = datetime.now(timezone.utc)
    db.commit()
    db.refresh(ticket)

    NotificationService.log_activity(
        db,
        action="PARKING_SLOT_ASSIGNED",
        user_id=int(current_user["sub"]),
        entity_type="valet_ticket",
        entity_id=ticket.id,
        details=f"Assigned slot {slot.slot_number} to vehicle {ticket.vehicle.license_plate}.",
    )
    return ticket


@router.put("/{ticket_id}/status", response_model=TicketOut)
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Update ticket lifecycle status."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    target_status = payload.status.lower()
    now = datetime.now(timezone.utc)
    ticket.status = target_status

    if target_status == "checked_in":
        ticket.check_in_time = now
    elif target_status == "parked":
        ticket.parked_time = now
    elif target_status == "retrieval_requested":
        ticket.retrieval_requested_time = now
    elif target_status in ("preparing", "in_retrieval"):
        ticket.status = "in_retrieval"
        ticket.preparing_at = now
    elif target_status == "ready_for_pickup":
        ticket.ready_at = now
    elif target_status == "completed":
        ticket.check_out_time = now
        if ticket.parking_slot:
            ticket.parking_slot.status = "available"

    db.commit()
    db.refresh(ticket)
    return ticket


@router.post("/{ticket_id}/pay")
def pay_valet_ticket(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
):
    """
    Deprecated direct payment click endpoint blocked to prevent unverified payments.
    Use /api/payments/{ticket_id}/create-order + verify-gateway or /record-desk-settlement.
    """
    raise HTTPException(
        status_code=400,
        detail="Payments require gateway verification or verified desk POS settlement via /api/payments.",
    )
