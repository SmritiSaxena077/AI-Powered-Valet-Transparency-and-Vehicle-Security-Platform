from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

try:
    import email_validator  # noqa: F401
    from pydantic import EmailStr
except ImportError:
    EmailStr = str  # Fallback to standard string if email-validator package is missing

# ----------------- AUTH & USER SCHEMAS -----------------
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    full_name: str = Field(..., min_length=2)
    phone: Optional[str] = None
    role: Optional[str] = "customer"  # customer, valet_staff, admin

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: int
    full_name: str
    email: str

class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    phone: Optional[str]
    role: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True

# ----------------- VEHICLE SCHEMAS -----------------
class VehicleCreate(BaseModel):
    license_plate: str
    make: str
    model: str
    year: Optional[int] = 2024
    color: str
    vehicle_type: Optional[str] = "Sedan"
    notes: Optional[str] = None

class VehicleOut(BaseModel):
    id: int
    customer_id: int
    license_plate: str
    make: str
    model: str
    year: Optional[int]
    color: str
    vehicle_type: str
    notes: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

# ----------------- VALET STAFF SCHEMAS -----------------
class StaffCreate(BaseModel):
    user_id: int
    employee_code: str
    phone_number: Optional[str]
    shift_status: Optional[str] = "active"

class StaffOut(BaseModel):
    id: int
    user_id: int
    employee_code: str
    phone_number: Optional[str]
    shift_status: str
    total_retrievals: int
    rating: float
    user: Optional[UserOut]

    class Config:
        from_attributes = True

# ----------------- PARKING SLOT SCHEMAS -----------------
class SlotCreate(BaseModel):
    slot_number: str
    section: Optional[str] = "A"
    floor_level: Optional[str] = "Ground"
    slot_type: Optional[str] = "Standard"
    distance_meters: Optional[float] = 40.0

class SlotOut(BaseModel):
    id: int
    slot_number: str
    section: str
    floor_level: str
    slot_type: str
    status: str
    distance_meters: float

    class Config:
        from_attributes = True

# ----------------- VALET TICKET SCHEMAS -----------------
class TicketCreate(BaseModel):
    vehicle_id: Optional[int] = None
    customer_name: Optional[str] = None
    vehicle_plate: Optional[str] = None
    vehicle_model: Optional[str] = None
    hotel_name: Optional[str] = "Grand Horizon Hotel & Suites"
    hotel_address: Optional[str] = None
    duration_hours: Optional[float] = 1.0
    hourly_rate: Optional[float] = 30.0
    payment_method: Optional[str] = "upi"
    payment_status: Optional[str] = "unpaid"
    notes: Optional[str] = None

class TicketAssignSlot(BaseModel):
    slot_id: int
    staff_id: Optional[int] = None

class TicketStatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = None

class TicketOut(BaseModel):
    id: int
    ticket_uuid: str
    customer_id: int
    vehicle_id: int
    staff_id: Optional[int]
    slot_id: Optional[int]
    status: str
    check_in_time: Optional[datetime]
    parked_time: Optional[datetime]
    retrieval_requested_time: Optional[datetime]
    check_out_time: Optional[datetime]
    qr_code_token: Optional[str]
    pin_code: Optional[str]
    estimated_wait_time_mins: Optional[float]
    fee: float
    payment_status: str
    notes: Optional[str]
    created_at: datetime
    vehicle: Optional[VehicleOut]
    customer: Optional[UserOut]
    parking_slot: Optional[SlotOut]

    class Config:
        from_attributes = True

# ----------------- DAMAGE & INSPECTION SCHEMAS -----------------
class DamageReportOut(BaseModel):
    id: int
    ticket_id: int
    phase: str
    angle: Optional[str]
    damage_type: str
    severity: str
    confidence_score: float
    bounding_box: Optional[str]
    is_new_damage: bool
    detection_method: str
    annotated_image_path: Optional[str]
    comparison_summary: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

class InspectionComparisonOut(BaseModel):
    ticket_id: int
    pre_existing_damages: List[DamageReportOut]
    new_damages_detected: List[DamageReportOut]
    total_new_damages: int
    structural_similarity_score: float
    status: str
    comparison_image_url: Optional[str]

# ----------------- GPS & JOYRIDE SCHEMAS -----------------
class GpsLogCreate(BaseModel):
    ticket_id: int
    vehicle_id: int
    latitude: float
    longitude: float
    speed_kmh: Optional[float] = 0.0
    heading: Optional[float] = 0.0
    is_simulated: Optional[bool] = True

class GpsLogOut(BaseModel):
    id: int
    ticket_id: int
    vehicle_id: int
    latitude: float
    longitude: float
    speed_kmh: float
    heading: float
    is_in_geofence: bool
    is_simulated: bool
    recorded_at: datetime

    class Config:
        from_attributes = True

class JoyrideAssessmentOut(BaseModel):
    is_joyride_risk: bool
    geofence_breach: bool
    speed_violation: bool
    current_speed_kmh: float
    speed_limit_kmh: float
    distance_from_center_meters: float
    geofence_radius_meters: float
    risk_level: str
    reasons: List[str]

# ----------------- SECURITY ALERT SCHEMAS -----------------
class AlertOut(BaseModel):
    id: int
    ticket_id: Optional[int]
    vehicle_id: Optional[int]
    alert_type: str
    severity: str
    title: str
    description: str
    status: str
    resolved_by: Optional[str]
    resolved_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True

class AlertResolveRequest(BaseModel):
    resolution_notes: Optional[str] = "Alert verified and resolved by authorized personnel."

# ----------------- RETRIEVAL & PREDICTION SCHEMAS -----------------
class RetrievalRequestCreate(BaseModel):
    ticket_id: int
    customer_notes: Optional[str] = None

class RetrievalRequestOut(BaseModel):
    id: int
    ticket_id: int
    customer_id: int
    assigned_staff_id: Optional[int]
    requested_at: datetime
    estimated_retrieval_mins: float
    actual_retrieval_mins: Optional[float]
    priority_score: float
    priority_level: str
    status: str
    customer_notes: Optional[str]

    class Config:
        from_attributes = True

class PredictionOut(BaseModel):
    ticket_id: int
    predicted_duration_minutes: float
    baseline_duration_minutes: float
    time_saved_minutes: float
    confidence_score: float
    priority_recommendation: str
    model_version: str

# ----------------- ADMIN & DASHBOARD SCHEMAS -----------------
class DashboardKPIs(BaseModel):
    total_customers: int
    total_vehicles: int
    currently_parked: int
    available_slots: int
    total_slots: int
    occupancy_rate: float
    active_alerts: int
    total_staff: int
    avg_retrieval_time_mins: float
    new_damages_count: int

class ActivityLogOut(BaseModel):
    id: int
    action: str
    entity_type: Optional[str]
    details: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True
