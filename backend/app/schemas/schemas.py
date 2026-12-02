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
    role: Optional[str] = "valet_staff"  # valet_staff, admin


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


# ----------------- CUSTOMER SCHEMA -----------------
class CustomerOut(BaseModel):
    id: int
    full_name: str
    phone: str
    email: Optional[str] = None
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
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    notes: Optional[str] = None


class VehicleOut(BaseModel):
    id: int
    customer_id: Optional[int] = None
    owner_customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    license_plate: str
    make: str
    model: str
    year: Optional[int] = None
    color: str
    vehicle_type: str
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ----------------- VALET STAFF SCHEMAS -----------------
class StaffCreate(BaseModel):
    user_id: int
    employee_code: str
    phone_number: Optional[str] = None
    shift_status: Optional[str] = "active"


class StaffCreateAdmin(BaseModel):
    full_name: str = Field(..., min_length=2)
    email: EmailStr
    password: str = Field(..., min_length=6)
    phone_number: Optional[str] = None
    employee_code: Optional[str] = None
    shift_status: Optional[str] = "active"


class StaffUpdateAdmin(BaseModel):
    shift_status: Optional[str] = None
    phone_number: Optional[str] = None
    is_active: Optional[bool] = None


class StaffOut(BaseModel):
    id: int
    user_id: int
    employee_code: str
    phone_number: Optional[str] = None
    shift_status: str
    total_retrievals: int
    rating: float
    user: Optional[UserOut] = None

    class Config:
        from_attributes = True


# ----------------- PARKING ZONE & SLOT SCHEMAS -----------------
class ZoneCreate(BaseModel):
    code: str
    name: str
    floor_level: str = "Ground"
    description: Optional[str] = None


class ZoneOut(BaseModel):
    id: int
    code: str
    name: str
    floor_level: str
    description: Optional[str] = None
    is_active: bool

    class Config:
        from_attributes = True


class SlotCreate(BaseModel):
    slot_number: str
    zone_id: Optional[int] = None
    section: Optional[str] = "A"
    floor_level: Optional[str] = "Ground"
    slot_type: Optional[str] = "Standard"
    distance_meters: Optional[float] = 40.0


class SlotOut(BaseModel):
    id: int
    slot_number: str
    zone_id: Optional[int] = None
    section: str
    floor_level: str
    slot_type: str
    status: str
    distance_meters: float

    class Config:
        from_attributes = True


# ----------------- VEHICLE IMAGE & HANDOVER SCHEMAS -----------------
class VehicleImageOut(BaseModel):
    id: int
    ticket_id: int
    vehicle_id: Optional[int] = None
    phase: str
    angle: str
    file_path: str
    uploaded_at: datetime

    class Config:
        from_attributes = True


class HandoverRequest(BaseModel):
    verification_method: str = "pin"  # pin, phone_last4, qr
    verified_code: str
    notes: Optional[str] = None


class HandoverOut(BaseModel):
    id: int
    ticket_id: int
    vehicle_id: int
    customer_name: str
    customer_phone: Optional[str] = None
    staff_id: Optional[int] = None
    verification_method: str
    verified_code: Optional[str] = None
    released_slot_number: Optional[str] = None
    checkin_time: Optional[datetime] = None
    handover_time: datetime
    total_duration_minutes: float
    notes: Optional[str] = None

    class Config:
        from_attributes = True


# ----------------- VALET TICKET & REGISTRATION SCHEMAS -----------------
class StaffVehicleRegisterRequest(BaseModel):
    customer_name: str = Field(..., min_length=2)
    customer_phone: str = Field(..., min_length=6)
    customer_email: Optional[str] = None
    license_plate: str = Field(..., min_length=3)
    brand: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    color: str = Field(..., min_length=2)
    vehicle_type: Optional[str] = "Sedan"
    slot_id: int
    notes: Optional[str] = None


class TicketCreate(BaseModel):
    vehicle_id: Optional[int] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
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


class SendTicketRequest(BaseModel):
    channel: str = "sms"  # sms, whatsapp
    phone: Optional[str] = None
    base_url: Optional[str] = None


class RetrievalSummaryOut(BaseModel):
    id: int
    status: str
    requested_at: datetime
    estimated_retrieval_mins: float
    priority_level: str
    customer_notes: Optional[str] = None

    class Config:
        from_attributes = True


class TicketOut(BaseModel):
    id: int
    ticket_uuid: str
    customer_id: Optional[int] = None
    walkin_customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    vehicle_id: int
    staff_id: Optional[int] = None
    slot_id: Optional[int] = None
    status: str
    check_in_time: Optional[datetime] = None
    parked_time: Optional[datetime] = None
    retrieval_requested_time: Optional[datetime] = None
    preparing_at: Optional[datetime] = None
    ready_at: Optional[datetime] = None
    check_out_time: Optional[datetime] = None
    qr_code_token: Optional[str] = None
    pin_code: Optional[str] = None
    estimated_wait_time_mins: Optional[float] = None
    fee: float
    payment_status: str
    ticket_delivery_status: Optional[str] = "pending"
    notes: Optional[str] = None
    created_at: datetime
    vehicle: Optional[VehicleOut] = None
    customer: Optional[UserOut] = None
    parking_slot: Optional[SlotOut] = None
    images: List[VehicleImageOut] = []
    retrieval_request: Optional[RetrievalSummaryOut] = None
    handover_record: Optional[HandoverOut] = None

    class Config:
        from_attributes = True


# ----------------- DAMAGE & INSPECTION SCHEMAS -----------------
class DamageReportOut(BaseModel):
    id: int
    ticket_id: int
    phase: str
    angle: Optional[str] = None
    damage_type: str
    severity: str
    confidence_score: float
    bounding_box: Optional[str] = None
    is_new_damage: bool
    detection_method: str
    annotated_image_path: Optional[str] = None
    comparison_summary: Optional[str] = None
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
    comparison_image_url: Optional[str] = None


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
    ticket_id: Optional[int] = None
    vehicle_id: Optional[int] = None
    alert_type: str
    severity: str
    title: str
    description: str
    status: str
    resolved_by: Optional[str] = None
    resolved_at: Optional[datetime] = None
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
    customer_id: Optional[int] = None
    requester_phone: Optional[str] = None
    assigned_staff_id: Optional[int] = None
    requested_at: datetime
    accepted_at: Optional[datetime] = None
    ready_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    estimated_retrieval_mins: float
    actual_retrieval_mins: Optional[float] = None
    priority_score: float
    priority_level: str
    status: str
    customer_notes: Optional[str] = None
    ticket_uuid: Optional[str] = None
    license_plate: Optional[str] = None
    vehicle_brand_model: Optional[str] = None
    vehicle_color: Optional[str] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    slot_number: Optional[str] = None
    floor_level: Optional[str] = None
    zone_code: Optional[str] = None
    pin_code: Optional[str] = None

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
    occupied_slots: int
    total_slots: int
    occupancy_rate: float
    pending_pickup_requests: int
    completed_handovers: int
    active_alerts: int
    total_staff: int
    avg_retrieval_time_mins: float
    new_damages_count: int


class ActivityLogOut(BaseModel):
    id: int
    action: str
    entity_type: Optional[str] = None
    details: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
