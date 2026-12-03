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
    role: Optional[str] = "valet_staff"


class StaffSelfRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2)
    email: EmailStr
    phone: str = Field(..., min_length=6)
    employee_id: str = Field(..., min_length=2, max_length=40)
    password: str = Field(..., min_length=6)
    confirm_password: str = Field(..., min_length=6)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    portal: Optional[str] = None  # 'valet_staff' or 'super_admin'


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: int
    full_name: str
    email: str
    account_status: str = "active"
    employee_id: Optional[str] = None


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    phone: Optional[str]
    role: str
    is_super_admin: bool = False
    account_status: str = "active"
    is_active: bool
    last_login: Optional[datetime] = None
    last_active_at: Optional[datetime] = None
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
    department: Optional[str] = "Valet Operations"
    salary_inr: Optional[float] = None
    private_notes: Optional[str] = None


class StaffUpdateAdmin(BaseModel):
    full_name: Optional[str] = None
    shift_status: Optional[str] = None
    account_status: Optional[str] = None
    assigned_zone: Optional[str] = None
    phone_number: Optional[str] = None
    department: Optional[str] = None
    salary_inr: Optional[float] = None
    private_notes: Optional[str] = None
    is_active: Optional[bool] = None


class StaffOut(BaseModel):
    id: int
    user_id: int
    employee_code: str
    phone_number: Optional[str] = None
    account_status: str = "active"
    assigned_zone: Optional[str] = None
    shift_status: str
    department: Optional[str] = "Valet Operations"
    salary_inr: Optional[float] = None
    private_notes: Optional[str] = None
    total_retrievals: int
    rating: float
    user: Optional[UserOut] = None

    class Config:
        from_attributes = True


# ----------------- PARKING ZONE, FLOOR & SLOT SCHEMAS -----------------
class FloorCreate(BaseModel):
    name: str
    floor_order: Optional[int] = 0
    description: Optional[str] = None


class FloorOut(BaseModel):
    id: int
    name: str
    floor_order: int
    description: Optional[str] = None
    is_active: bool

    class Config:
        from_attributes = True


class ZoneCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=20)
    name: str = Field(..., min_length=2, max_length=100)
    floor_level: str = "Ground"
    description: Optional[str] = None


class ZoneUpdate(BaseModel):
    name: Optional[str] = None
    floor_level: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None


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
    inspection_id: Optional[int] = None
    inspection_type: Optional[str] = "ENTRY"
    phase: str
    angle: str
    file_path: str
    employee_id: Optional[str] = None
    quality_score: Optional[float] = None
    quality_status: Optional[str] = None
    capture_warnings: Optional[str] = None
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
    valet_employee_id: Optional[str] = None
    otp_verified: Optional[bool] = True
    handover_status: Optional[str] = "completed"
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
    public_access_token: Optional[str] = None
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
    base_fee: Optional[float] = 100.0
    tax_amount: Optional[float] = 18.0
    fee: float
    payment_status: str
    ticket_delivery_status: Optional[str] = "pending"
    handover_otp_verified: Optional[bool] = False
    customer_rating: Optional[int] = None
    customer_feedback: Optional[str] = None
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
    vehicle_part: Optional[str] = None
    damage_type: str
    severity: str
    confidence_score: float
    part_confidence: Optional[float] = None
    bounding_box: Optional[str] = None
    damage_coordinates: Optional[str] = None
    classification_status: Optional[str] = None
    is_new_damage: bool
    detection_method: str
    annotated_image_path: Optional[str] = None
    comparison_summary: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class InspectionComparisonOut(BaseModel):
    ticket_id: int
    angle: Optional[str] = "front"
    overall_classification: Optional[str] = None
    alignment_quality: Optional[str] = None
    inlier_count: Optional[int] = 0
    quality_notes: List[str] = []
    pre_existing_damages: List[DamageReportOut]
    new_damages_detected: List[DamageReportOut]
    uncertain_findings: List[DamageReportOut] = []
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
    accuracy_meters: Optional[float] = None
    is_simulated: Optional[bool] = False
    source: Optional[str] = "android_gps"


class GpsLogOut(BaseModel):
    id: int
    ticket_id: int
    vehicle_id: int
    latitude: float
    longitude: float
    speed_kmh: float
    heading: float
    accuracy_meters: Optional[float] = None
    distance_from_hub_meters: Optional[float] = None
    distance_delta_meters: Optional[float] = None
    is_moving: Optional[bool] = False
    is_in_geofence: bool
    is_simulated: bool
    source: Optional[str] = "android_gps"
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
    last_latitude: Optional[float] = None
    last_longitude: Optional[float] = None
    speed_kmh: Optional[float] = None
    distance_travelled_meters: Optional[float] = None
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
    maintenance_slots: int = 0
    total_slots: int
    active_total_slots: int = 0
    occupancy_rate: float
    pending_pickup_requests: int
    completed_handovers: int
    total_revenue: float = 0.0
    daily_revenue: float = 0.0
    weekly_revenue: float = 0.0
    monthly_revenue: float = 0.0
    avg_stay_duration_mins: float = 0.0
    avg_retrieval_time_mins: float
    active_alerts: int
    total_staff: int
    active_staff: int = 0
    pending_approvals: int = 0
    new_damages_count: int
    daily_checkins_series: List[Dict[str, Any]] = []
    slot_map_preview: List[Dict[str, Any]] = []


# ----------------- OTP, PAYMENT & ALERT SCHEMAS -----------------
class OtpVerifyHandoverRequest(BaseModel):
    otp_code: str = Field(..., min_length=4, max_length=10)
    notes: Optional[str] = None


class OtpVerifyOnlyRequest(BaseModel):
    otp_code: str = Field(..., min_length=6, max_length=6)


class ConfirmHandoverRequest(BaseModel):
    notes: Optional[str] = None


class OtpVerifyOnlyResponse(BaseModel):
    verified: bool
    message: str
    ticket_id: int
    ticket_uuid: str
    otp_verification_id: int
    verified_at: datetime


class ManagementFallbackHandoverRequest(BaseModel):
    reason: str = Field(..., min_length=5)
    notes: Optional[str] = None


class DeskSettlementRequest(BaseModel):
    payment_method: str = "upi_terminal"  # upi_terminal, cash_desk, card_pos
    reference_id: Optional[str] = None
    notes: Optional[str] = None


class GatewayVerifyRequest(BaseModel):
    provider: str  # razorpay, stripe
    order_id: str
    payment_id: str
    signature: str


class SecurityThresholdUpdate(BaseModel):
    geofence_center_lat: Optional[float] = None
    geofence_center_lng: Optional[float] = None
    geofence_radius_meters: Optional[float] = None
    speed_limit_kmh: Optional[float] = None
    parked_drift_threshold_meters: Optional[float] = None
    max_excursion_meters: Optional[float] = None
    gps_disconnect_timeout_seconds: Optional[int] = None


class ActivityLogOut(BaseModel):
    id: int
    action: str
    entity_type: Optional[str] = None
    details: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
