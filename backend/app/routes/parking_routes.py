from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import ParkingSlot, ParkingZone, ParkingFloor, ValetTicket
from app.schemas.schemas import (
    SlotOut, SlotCreate, ZoneCreate, ZoneUpdate, ZoneOut, FloorCreate, FloorOut
)
from app.core.security import require_roles

router = APIRouter(prefix="/api/parking", tags=["Parking Zones, Floors & Slots"])


def _get_or_create_floor(db: Session, floor_name: str) -> ParkingFloor:
    clean = floor_name.strip()
    fl = db.query(ParkingFloor).filter(func.lower(ParkingFloor.name) == clean.lower()).first()
    if not fl:
        order = 0 if "ground" in clean.lower() else (-1 if "basement" in clean.lower() else 1)
        fl = ParkingFloor(name=clean, floor_order=order, is_active=True)
        db.add(fl)
        db.commit()
        db.refresh(fl)
    return fl


@router.get("/floors", response_model=List[FloorOut])
def list_parking_floors(
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve all configured parking floors."""
    return db.query(ParkingFloor).order_by(ParkingFloor.floor_order.desc(), ParkingFloor.name.asc()).all()


@router.post("/floors", response_model=FloorOut, status_code=status.HTTP_201_CREATED)
def create_parking_floor(
    payload: FloorCreate,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: create a parking floor level with case-insensitive duplicate protection."""
    clean_name = payload.name.strip()
    if db.query(ParkingFloor).filter(func.lower(ParkingFloor.name) == clean_name.lower()).first():
        raise HTTPException(status_code=400, detail=f"Parking floor '{clean_name}' already exists.")
    fl = ParkingFloor(
        name=clean_name,
        floor_order=payload.floor_order or 0,
        description=payload.description,
        is_active=True,
    )
    db.add(fl)
    db.commit()
    db.refresh(fl)
    return fl


@router.get("/zones", response_model=List[ZoneOut])
def list_parking_zones(
    include_inactive: bool = False,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve parking zones and floors (requires authenticated staff or management)."""
    q = db.query(ParkingZone)
    if not include_inactive and current_user.get("role") != "admin":
        q = q.filter(ParkingZone.is_active == True)
    return q.order_by(ParkingZone.code).all()


@router.post("/zones", response_model=ZoneOut, status_code=status.HTTP_201_CREATED)
def create_parking_zone(
    payload: ZoneCreate,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: create a new parking zone with case-insensitive duplicate checking on code and name."""
    code = payload.code.strip().upper()
    name = payload.name.strip()
    floor_name = payload.floor_level.strip() or "Ground"

    dup_code = db.query(ParkingZone).filter(func.lower(ParkingZone.code) == code.lower()).first()
    if dup_code:
        raise HTTPException(
            status_code=400,
            detail=f"Parking zone code '{code}' already exists ('{dup_code.name}'). Edit the existing zone or choose another code.",
        )

    dup_name = db.query(ParkingZone).filter(func.lower(ParkingZone.name) == name.lower()).first()
    if dup_name:
        raise HTTPException(
            status_code=400,
            detail=f"A parking zone named '{dup_name.name}' already exists (code '{dup_name.code}').",
        )

    _get_or_create_floor(db, floor_name)
    zone = ParkingZone(
        code=code,
        name=name,
        floor_level=floor_name,
        description=payload.description,
        is_active=True,
    )
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return zone


@router.put("/zones/{zone_id}", response_model=ZoneOut)
def update_parking_zone(
    zone_id: int,
    payload: ZoneUpdate,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: edit an existing parking zone or activate/deactivate it safely."""
    zone = db.query(ParkingZone).filter(ParkingZone.id == zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Parking zone not found.")

    if payload.name is not None:
        clean_name = payload.name.strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Zone name cannot be empty.")
        dup_name = (
            db.query(ParkingZone)
            .filter(func.lower(ParkingZone.name) == clean_name.lower(), ParkingZone.id != zone.id)
            .first()
        )
        if dup_name:
            raise HTTPException(status_code=400, detail=f"Another zone already uses the name '{clean_name}'.")
        zone.name = clean_name

    if payload.floor_level is not None:
        clean_floor = payload.floor_level.strip() or "Ground"
        fl = _get_or_create_floor(db, clean_floor)
        zone.floor_level = fl.name
        for s in db.query(ParkingSlot).filter(ParkingSlot.zone_id == zone.id).all():
            s.floor_level = fl.name
            s.floor_id = fl.id

    if payload.description is not None:
        zone.description = payload.description

    if payload.is_active is not None:
        if payload.is_active is False:
            occupied_cnt = (
                db.query(ParkingSlot)
                .filter(ParkingSlot.zone_id == zone.id, ParkingSlot.status == "occupied")
                .count()
            )
            if occupied_cnt > 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot deactivate Zone '{zone.code}': {occupied_cnt} slot(s) are currently occupied.",
                )
        zone.is_active = payload.is_active

    db.commit()
    db.refresh(zone)
    return zone


@router.delete("/zones/{zone_id}")
def delete_parking_zone(
    zone_id: int,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: delete a zone only if it has zero occupied slots and zero active tickets."""
    zone = db.query(ParkingZone).filter(ParkingZone.id == zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Parking zone not found.")

    slots = db.query(ParkingSlot).filter(ParkingSlot.zone_id == zone.id).all()
    if any(s.status == "occupied" for s in slots):
        raise HTTPException(status_code=400, detail="Cannot delete a zone with occupied parking slots.")

    slot_ids = [s.id for s in slots]
    if slot_ids and db.query(ValetTicket).filter(ValetTicket.slot_id.in_(slot_ids)).count() > 0:
        raise HTTPException(
            status_code=400,
            detail="Zone has historical parking records. Deactivate it instead of deleting to preserve audit history.",
        )

    for s in slots:
        db.delete(s)
    db.delete(zone)
    db.commit()
    return {"message": f"Zone '{zone.code}' deleted."}


@router.get("/slots", response_model=List[SlotOut])
def get_parking_slots(
    section: Optional[str] = None,
    floor_level: Optional[str] = None,
    status_filter: Optional[str] = None,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve parking slots from active zones (Management can view all)."""
    query = db.query(ParkingSlot).outerjoin(ParkingZone, ParkingSlot.zone_id == ParkingZone.id)
    if current_user.get("role") != "admin":
        query = query.filter(or_(ParkingSlot.zone_id == None, ParkingZone.is_active == True))
    if section:
        query = query.filter(func.lower(ParkingSlot.section) == section.strip().lower())
    if floor_level:
        query = query.filter(func.lower(ParkingSlot.floor_level) == floor_level.strip().lower())
    if status_filter:
        query = query.filter(ParkingSlot.status == status_filter)
    return query.order_by(ParkingSlot.section, ParkingSlot.slot_number).all()


@router.get("/stats")
def get_parking_stats(
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Summary of active slot capacity, occupied vs available spaces."""
    active_q = (
        db.query(ParkingSlot)
        .outerjoin(ParkingZone, ParkingSlot.zone_id == ParkingZone.id)
        .filter(or_(ParkingSlot.zone_id == None, ParkingZone.is_active == True))
    )
    total = active_q.count()
    occupied = active_q.filter(ParkingSlot.status == "occupied").count()
    maintenance = active_q.filter(ParkingSlot.status == "maintenance").count()
    active_capacity = max(0, total - maintenance)
    available = max(0, active_capacity - occupied)
    occupancy_rate = round((occupied / active_capacity * 100), 1) if active_capacity > 0 else 0.0

    return {
        "total_slots": total,
        "active_total_slots": active_capacity,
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
    """Management-only endpoint to create a new parking slot with case-insensitive duplicate guard."""
    slot_num = payload.slot_number.strip().upper()
    existing = db.query(ParkingSlot).filter(func.lower(ParkingSlot.slot_number) == slot_num.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Parking slot '{slot_num}' already exists.")

    zone = None
    if payload.zone_id:
        zone = db.query(ParkingZone).filter(ParkingZone.id == payload.zone_id).first()
    elif payload.section:
        zone = db.query(ParkingZone).filter(func.lower(ParkingZone.code) == payload.section.strip().lower()).first()

    floor_name = zone.floor_level if zone else (payload.floor_level or "Ground")
    fl = _get_or_create_floor(db, floor_name)

    new_slot = ParkingSlot(
        slot_number=slot_num,
        zone_id=zone.id if zone else None,
        floor_id=fl.id,
        section=(zone.code if zone else (payload.section or "A")).upper(),
        floor_level=fl.name,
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
