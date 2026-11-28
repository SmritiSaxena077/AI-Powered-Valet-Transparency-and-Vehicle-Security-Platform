from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import Vehicle, User
from app.schemas.schemas import VehicleCreate, VehicleOut
from app.core.security import require_roles

router = APIRouter(prefix="/api/vehicles", tags=["Vehicles"])

@router.get("", response_model=List[VehicleOut])
def get_vehicles(
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """List vehicles. Customers see only their own; Staff/Admin see all registered vehicles."""
    user_id = int(current_user["sub"])
    role = current_user["role"]

    if role == "customer":
        vehicles = db.query(Vehicle).filter(Vehicle.customer_id == user_id).all()
    else:
        vehicles = db.query(Vehicle).all()
    return vehicles

@router.post("", response_model=VehicleOut, status_code=status.HTTP_201_CREATED)
def create_vehicle(
    payload: VehicleCreate,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Add a new vehicle to the user's profile."""
    user_id = int(current_user["sub"])
    
    # Check if plate already registered
    existing = db.query(Vehicle).filter(Vehicle.license_plate == payload.license_plate.strip().upper()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"A vehicle with license plate {payload.license_plate.upper()} is already registered."
        )

    new_vehicle = Vehicle(
        customer_id=user_id,
        license_plate=payload.license_plate.strip().upper(),
        make=payload.make.strip(),
        model=payload.model.strip(),
        year=payload.year or 2024,
        color=payload.color.strip(),
        vehicle_type=payload.vehicle_type or "Sedan",
        notes=payload.notes
    )
    db.add(new_vehicle)
    db.commit()
    db.refresh(new_vehicle)
    return new_vehicle

@router.get("/{vehicle_id}", response_model=VehicleOut)
def get_vehicle_by_id(
    vehicle_id: int,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Get single vehicle details."""
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found.")

    user_id = int(current_user["sub"])
    role = current_user["role"]
    if role == "customer" and vehicle.customer_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied to this vehicle record.")

    return vehicle
