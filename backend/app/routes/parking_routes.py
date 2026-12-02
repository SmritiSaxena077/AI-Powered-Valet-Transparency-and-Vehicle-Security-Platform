from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import ParkingSlot, ParkingZone
from app.schemas.schemas import SlotOut, SlotCreate, ZoneCreate, ZoneOut
from app.core.security import require_roles

router = APIRouter(prefix="/api/parking", tags=["Parking Zones & Slots"])


@router.get("/zones", response_model=List[ZoneOut])
def list_parking_zones(db: Session = Depends(get_db)):
    """Retrieve all configured parking zones and floors."""
    return db.query(ParkingZone).order_by(ParkingZone.code).all()


@router.post("/zones", response_model=ZoneOut, status_code=status.HTTP_201_CREATED)
def create_parking_zone(
    payload: ZoneCreate,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: create a new parking zone and floor."""
    code = payload.code.strip().upper()
    existing = db.query(ParkingZone).filter(ParkingZone.code == code).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Parking zone '{code}' already exists.")

    zone = ParkingZone(
        code=code,
        name=payload.name.strip(),
        floor_level=payload.floor_level.strip(),
        description=payload.description,
        is_active=True,
    )
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return zone


@router.get("/slots", response_model=List[SlotOut])
def get_parking_slots(
    section: Optional[str] = None,
    floor_level: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Retrieve all parking slots with optional filtering by zone/section, floor, or status."""
    query = db.query(ParkingSlot)
    if section:
        query = query.filter(ParkingSlot.section == section)
    if floor_level:
        query = query.filter(ParkingSlot.floor_level == floor_level)
    if status_filter:
        query = query.filter(ParkingSlot.status == status_filter)
    return query.order_by(ParkingSlot.section, ParkingSlot.slot_number).all()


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
        "occupancy_rate_pct": occupancy_rate,
    }


@router.post("/slots", response_model=SlotOut, status_code=status.HTTP_201_CREATED)
def create_parking_slot(
    payload: SlotCreate,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only endpoint to create a new parking slot."""
    slot_num = payload.slot_number.strip().upper()
    existing = db.query(ParkingSlot).filter(ParkingSlot.slot_number == slot_num).first()
    if existing:
        raise HTTPException(status_code=400, detail="Slot number already exists.")

    zone = None
    if payload.zone_id:
        zone = db.query(ParkingZone).filter(ParkingZone.id == payload.zone_id).first()
    elif payload.section:
        zone = db.query(ParkingZone).filter(ParkingZone.code == payload.section.strip().upper()).first()

    new_slot = ParkingSlot(
        slot_number=slot_num,
        zone_id=zone.id if zone else None,
        section=(zone.code if zone else (payload.section or "A")).upper(),
        floor_level=zone.floor_level if zone else (payload.floor_level or "Ground"),
        slot_type=payload.slot_type or "Standard",
        distance_meters=payload.distance_meters or 40.0,
        status="available",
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
    if slot.status == "occupied":
        raise HTTPException(status_code=400, detail="Cannot put an occupied slot into maintenance.")

    if slot.status == "available":
        slot.status = "maintenance"
    elif slot.status == "maintenance":
        slot.status = "available"
    db.commit()
    return {"message": f"Slot {slot.slot_number} status updated to {slot.status}.", "status": slot.status}


@router.delete("/slots/{slot_id}")
def delete_parking_slot(
    slot_id: int,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: delete an unoccupied parking slot."""
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Slot not found.")
    if slot.status == "occupied":
        raise HTTPException(status_code=400, detail="Cannot delete an occupied parking slot.")
    db.delete(slot)
    db.commit()
    return {"message": f"Slot {slot.slot_number} deleted."}
