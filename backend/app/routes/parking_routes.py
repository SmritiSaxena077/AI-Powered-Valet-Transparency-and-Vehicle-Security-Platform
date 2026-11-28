from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import ParkingSlot
from app.schemas.schemas import SlotOut, SlotCreate
from app.core.security import require_roles

router = APIRouter(prefix="/api/parking", tags=["Parking Slots"])

@router.get("/slots", response_model=List[SlotOut])
def get_parking_slots(
    section: str = None,
    status_filter: str = None,
    db: Session = Depends(get_db)
):
    """Retrieve all parking slots with optional filtering by section or status."""
    query = db.query(ParkingSlot)
    if section:
        query = query.filter(ParkingSlot.section == section)
    if status_filter:
        query = query.filter(ParkingSlot.status == status_filter)
    return query.order_by(ParkingSlot.slot_number).all()

@router.get("/stats")
def get_parking_stats(db: Session = Depends(get_db)):
    """Summary of slot capacity, occupied vs available spaces."""
    total = db.query(ParkingSlot).count()
    occupied = db.query(ParkingSlot).filter(ParkingSlot.status == "occupied").count()
    available = db.query(ParkingSlot).filter(ParkingSlot.status == "available").count()
    maintenance = db.query(ParkingSlot).filter(ParkingSlot.status == "maintenance").count()

    occupancy_rate = round((occupied / total * 100), 1) if total > 0 else 0.0

    return {
        "total_slots": total,
        "occupied_slots": occupied,
        "available_slots": available,
        "maintenance_slots": maintenance,
        "occupancy_rate_pct": occupancy_rate
    }

@router.post("/slots", response_model=SlotOut, status_code=status.HTTP_201_CREATED)
def create_parking_slot(
    payload: SlotCreate,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Admin endpoint to create a new parking slot."""
    existing = db.query(ParkingSlot).filter(ParkingSlot.slot_number == payload.slot_number).first()
    if existing:
        raise HTTPException(status_code=400, detail="Slot number already exists.")

    new_slot = ParkingSlot(
        slot_number=payload.slot_number.strip().upper(),
        section=payload.section or "A",
        floor_level=payload.floor_level or "Ground",
        slot_type=payload.slot_type or "Standard",
        distance_meters=payload.distance_meters or 40.0,
        status="available"
    )
    db.add(new_slot)
    db.commit()
    db.refresh(new_slot)
    return new_slot

@router.put("/slots/{slot_id}/toggle-status")
def toggle_slot_status(
    slot_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Toggle slot between available and maintenance."""
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Slot not found.")

    if slot.status == "available":
        slot.status = "maintenance"
    elif slot.status == "maintenance":
        slot.status = "available"
    db.commit()
    return {"message": f"Slot {slot.slot_number} status updated to {slot.status}."}
