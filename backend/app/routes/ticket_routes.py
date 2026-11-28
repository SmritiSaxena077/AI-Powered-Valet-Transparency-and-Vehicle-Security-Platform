import uuid
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import ValetTicket, Vehicle, ParkingSlot, ValetStaff, User
from app.schemas.schemas import TicketCreate, TicketOut, TicketStatusUpdate, TicketAssignSlot
from app.core.security import require_roles
from app.utils.qr_generator import generate_ticket_qr_base64
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/tickets", tags=["Valet Tickets"])

@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_valet_ticket(
    payload: TicketCreate,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Customer requests valet parking for one of their vehicles."""
    user_id = int(current_user["sub"])
    # Resolve vehicle or auto-register for customer if plate and model provided
    vehicle = None
    if payload.vehicle_id:
        vehicle = db.query(Vehicle).filter(Vehicle.id == payload.vehicle_id).first()
    elif payload.vehicle_plate:
        # Check if plate already registered
        vehicle = db.query(Vehicle).filter(Vehicle.license_plate == payload.vehicle_plate.upper().strip()).first()
        if not vehicle:
            vehicle = Vehicle(
                customer_id=user_id,
                license_plate=payload.vehicle_plate.upper().strip(),
                make=payload.vehicle_model.split()[0] if payload.vehicle_model else "Vehicle",
                model=payload.vehicle_model if payload.vehicle_model else "Custom Model",
                year=2024,
                color="Standard",
                vehicle_type="Car"
            )
            db.add(vehicle)
            db.commit()
            db.refresh(vehicle)
    else:
        # Fallback to customer's first vehicle if exists
        vehicle = db.query(Vehicle).filter(Vehicle.customer_id == user_id).first()

    if not vehicle:
        raise HTTPException(status_code=400, detail="Vehicle details or valid vehicle_id required.")

    # Calculate fee based on duration hours @ 30 Rs/hr
    duration = max(1.0, float(payload.duration_hours or 1.0))
    rate = float(payload.hourly_rate or 30.0)
    calculated_fee = round(duration * rate, 2)

    # Format destination and notes
    destination_info = f"Hotel/Venue: {payload.hotel_name or 'City Portico'} | Expected Stay: {duration:.1f} hrs @ Rs.{rate:.0f}/hr"
    combined_notes = f"{destination_info} | Method: {payload.payment_method or 'Cash'}"
    if payload.notes:
        combined_notes += f" | Note: {payload.notes}"

    # Generate unique ticket UUID
    t_uuid = f"TKT-{uuid.uuid4().hex[:8].upper()}"
    pin = str(uuid.uuid4().int)[:4]

    new_ticket = ValetTicket(
        ticket_uuid=t_uuid,
        customer_id=user_id if current_user["role"] == "customer" else vehicle.customer_id,
        vehicle_id=vehicle.id,
        status="requested",
        qr_code_token=f"QR-{t_uuid}",
        pin_code=pin,
        fee=calculated_fee,
        payment_status=payload.payment_status or ("paid" if payload.payment_method in ["upi", "fastag", "cash_entry"] else "unpaid"),
        notes=combined_notes,
        created_at=datetime.now(timezone.utc)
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
        details=f"Valet ticket {t_uuid} requested for vehicle {vehicle.license_plate}."
    )

    return new_ticket

@router.get("", response_model=List[TicketOut])
def list_tickets(
    status_filter: Optional[str] = None,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """List valet tickets. Customers see their own; Staff/Admin see all."""
    user_id = int(current_user["sub"])
    role = current_user["role"]

    query = db.query(ValetTicket)
    if role == "customer":
        query = query.filter(ValetTicket.customer_id == user_id)
    if status_filter:
        query = query.filter(ValetTicket.status == status_filter)

    return query.order_by(ValetTicket.created_at.desc()).all()

@router.get("/{ticket_identifier}", response_model=TicketOut)
def get_ticket_details(
    ticket_identifier: str,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve digital valet ticket details by UUID or numeric ID."""
    if ticket_identifier.isdigit():
        ticket = db.query(ValetTicket).filter(ValetTicket.id == int(ticket_identifier)).first()
    else:
        ticket = db.query(ValetTicket).filter(ValetTicket.ticket_uuid == ticket_identifier).first()

    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    user_id = int(current_user["sub"])
    role = current_user["role"]
    if role == "customer" and ticket.customer_id != user_id:
        raise HTTPException(status_code=403, detail="Unauthorized access to this ticket.")

    return ticket

@router.get("/{ticket_identifier}/qr")
def get_ticket_qr_code(
    ticket_identifier: str,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Generates and returns base64 QR code image payload for the digital ticket."""
    if ticket_identifier.isdigit():
        ticket = db.query(ValetTicket).filter(ValetTicket.id == int(ticket_identifier)).first()
    else:
        ticket = db.query(ValetTicket).filter(ValetTicket.ticket_uuid == ticket_identifier).first()

    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    qr_base64 = generate_ticket_qr_base64(ticket.ticket_uuid, ticket.pin_code or "1234")
    return {
        "ticket_uuid": ticket.ticket_uuid,
        "pin_code": ticket.pin_code,
        "qr_code_image": qr_base64,
        "verification_url": f"/ticket/{ticket.ticket_uuid}"
    }

@router.put("/{ticket_id}/assign-slot", response_model=TicketOut)
def assign_parking_slot(
    ticket_id: int,
    payload: TicketAssignSlot,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Staff assigns a parking slot and attendant to the ticket."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    slot = db.query(ParkingSlot).filter(ParkingSlot.id == payload.slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Parking slot not found.")

    # Free previous slot if any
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
        details=f"Assigned slot {slot.slot_number} to vehicle {ticket.vehicle.license_plate}."
    )

    return ticket

@router.put("/{ticket_id}/status", response_model=TicketOut)
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    current_user: dict = Depends(require_roles(["valet_staff", "admin", "customer"])),
    db: Session = Depends(get_db)
):
    """Update ticket lifecycle status."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    target_status = payload.status.lower()
    ticket.status = target_status

    if target_status == "checked_in":
        ticket.check_in_time = datetime.now(timezone.utc)
    elif target_status == "parked":
        ticket.parked_time = datetime.now(timezone.utc)
    elif target_status == "retrieval_requested":
        ticket.retrieval_requested_time = datetime.now(timezone.utc)
    elif target_status == "completed":
        ticket.check_out_time = datetime.now(timezone.utc)
        if ticket.parking_slot:
            ticket.parking_slot.status = "available"

    db.commit()
    db.refresh(ticket)
    return ticket


@router.post("/{ticket_id}/pay", response_model=TicketOut)
def pay_valet_ticket(
    ticket_id: int,
    payment_method: str = "card",
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Process valet ticket payment and mark payment_status as paid."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    user_id = int(current_user["sub"])
    if current_user["role"] == "customer" and ticket.customer_id != user_id:
        raise HTTPException(status_code=403, detail="Unauthorized access to this ticket.")

    ticket.payment_status = "paid"
    db.commit()
    db.refresh(ticket)

    NotificationService.log_activity(
        db,
        action="TICKET_PAID",
        user_id=user_id,
        entity_type="valet_ticket",
        entity_id=ticket.id,
        details=f"Payment of ${ticket.fee:.2f} completed via {payment_method.upper()} for ticket {ticket.ticket_uuid}."
    )

    return ticket
