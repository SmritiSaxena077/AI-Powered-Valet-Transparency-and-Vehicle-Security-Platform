import uuid
import secrets
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime,
    ForeignKey, Text
)
from sqlalchemy.orm import relationship
from app.database.session import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(191), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(150), nullable=False)
    phone = Column(String(30), nullable=True)
    role = Column(String(30), default="valet_staff", nullable=False)  # super_admin, valet_staff
    is_super_admin = Column(Boolean, default=False)
    account_status = Column(String(30), default="active", nullable=False)  # pending, active, deactivated
    is_active = Column(Boolean, default=True)
    last_login = Column(DateTime, nullable=True)
    last_active_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    vehicles = relationship("Vehicle", back_populates="customer")
    tickets = relationship("ValetTicket", back_populates="customer", foreign_keys="ValetTicket.customer_id")
    staff_profile = relationship("ValetStaff", back_populates="user", uselist=False)
    activity_logs = relationship("ActivityLog", back_populates="user")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    phone = Column(String(30), index=True, nullable=False)
    email = Column(String(191), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    vehicles = relationship("Vehicle", back_populates="owner_customer")
    tickets = relationship("ValetTicket", back_populates="walkin_customer")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    owner_customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    customer_name = Column(String(150), nullable=True)
    customer_phone = Column(String(30), nullable=True)
    license_plate = Column(String(50), unique=True, index=True, nullable=False)
    make = Column(String(50), nullable=False)
    model = Column(String(50), nullable=False)
    year = Column(Integer, nullable=True)
    color = Column(String(30), nullable=False)
    vehicle_type = Column(String(30), default="Sedan")  # Sedan, SUV, Luxury, Electric, Sports
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    customer = relationship("User", back_populates="vehicles")
    owner_customer = relationship("Customer", back_populates="vehicles")
    tickets = relationship("ValetTicket", back_populates="vehicle")
    images = relationship("VehicleImage", back_populates="vehicle")
    gps_logs = relationship("GpsTracking", back_populates="vehicle")
    alerts = relationship("SecurityAlert", back_populates="vehicle")


class ValetStaff(Base):
    __tablename__ = "valet_staff"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    employee_code = Column(String(50), unique=True, index=True, nullable=False)
    phone_number = Column(String(30), nullable=True)
    account_status = Column(String(30), default="pending", nullable=False)  # pending, active, deactivated
    assigned_zone = Column(String(30), nullable=True)
    shift_status = Column(String(30), default="active")  # active, on_break, off_duty
    department = Column(String(60), default="Valet Operations")
    salary_inr = Column(Float, nullable=True)
    private_notes = Column(Text, nullable=True)
    total_retrievals = Column(Integer, default=0)
    rating = Column(Float, default=5.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="staff_profile")
    assigned_tickets = relationship("ValetTicket", back_populates="staff", foreign_keys="ValetTicket.staff_id")


class ParkingZone(Base):
    __tablename__ = "parking_zones"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(30), unique=True, index=True, nullable=False)  # A, B, VIP, EV
    name = Column(String(100), nullable=False)
    floor_level = Column(String(40), default="Ground", nullable=False)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    slots = relationship("ParkingSlot", back_populates="zone")


class ParkingFloor(Base):
    __tablename__ = "parking_floors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, index=True, nullable=False)  # Ground, Basement 1, etc.
    floor_order = Column(Integer, default=0)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    slots = relationship("ParkingSlot", back_populates="floor")


class ParkingSlot(Base):
    __tablename__ = "parking_slots"

    id = Column(Integer, primary_key=True, index=True)
    slot_number = Column(String(30), unique=True, index=True, nullable=False)
    zone_id = Column(Integer, ForeignKey("parking_zones.id", ondelete="SET NULL"), nullable=True)
    floor_id = Column(Integer, ForeignKey("parking_floors.id", ondelete="SET NULL"), nullable=True)
    section = Column(String(30), default="A")  # Zone A, B, VIP, EV
    floor_level = Column(String(30), default="Ground")  # Ground, Basement 1, Basement 2
    slot_type = Column(String(30), default="Standard")  # Standard, VIP, EV, Oversized
    status = Column(String(30), default="available")  # available, occupied, reserved, maintenance
    distance_meters = Column(Float, default=50.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    zone = relationship("ParkingZone", back_populates="slots")
    floor = relationship("ParkingFloor", back_populates="slots")
    tickets = relationship("ValetTicket", back_populates="parking_slot")


class ValetTicket(Base):
    __tablename__ = "valet_tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_uuid = Column(String(64), unique=True, index=True, default=lambda: str(uuid.uuid4()))
    public_access_token = Column(String(128), unique=True, index=True, default=lambda: secrets.token_urlsafe(24))
    customer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    walkin_customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    customer_name = Column(String(150), nullable=True)
    customer_phone = Column(String(30), nullable=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("valet_staff.id", ondelete="SET NULL"), nullable=True)
    slot_id = Column(Integer, ForeignKey("parking_slots.id", ondelete="SET NULL"), nullable=True)

    # Status: checked_in -> parked -> retrieval_requested -> in_retrieval (preparing/locating/on_the_way) -> ready_for_pickup -> completed
    status = Column(String(30), default="parked", index=True, nullable=False)

    check_in_time = Column(DateTime, nullable=True)
    parked_time = Column(DateTime, nullable=True)
    retrieval_requested_time = Column(DateTime, nullable=True)
    preparing_at = Column(DateTime, nullable=True)
    ready_at = Column(DateTime, nullable=True)
    check_out_time = Column(DateTime, nullable=True)

    qr_code_token = Column(String(128), unique=True, nullable=True)
    pin_code = Column(String(10), default="1234")
    estimated_wait_time_mins = Column(Float, default=8.0)
    base_fee = Column(Float, default=100.0)
    tax_amount = Column(Float, default=18.0)
    fee = Column(Float, default=118.0)
    payment_status = Column(String(20), default="pending")  # pending, paid, failed, refunded
    ticket_delivery_status = Column(String(30), default="pending")
    handover_otp_verified = Column(Boolean, default=False)
    customer_rating = Column(Integer, nullable=True)
    customer_feedback = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    customer = relationship("User", back_populates="tickets", foreign_keys=[customer_id])
    walkin_customer = relationship("Customer", back_populates="tickets")
    vehicle = relationship("Vehicle", back_populates="tickets")
    staff = relationship("ValetStaff", back_populates="assigned_tickets", foreign_keys=[staff_id])
    parking_slot = relationship("ParkingSlot", back_populates="tickets")
    images = relationship("VehicleImage", back_populates="ticket", cascade="all, delete-orphan")
    inspections = relationship("VehicleInspection", back_populates="ticket", cascade="all, delete-orphan")
    damage_reports = relationship("DamageReport", back_populates="ticket", cascade="all, delete-orphan")
    gps_logs = relationship("GpsTracking", back_populates="ticket", cascade="all, delete-orphan")
    security_alerts = relationship("SecurityAlert", back_populates="ticket", cascade="all, delete-orphan")
    retrieval_request = relationship("RetrievalRequest", back_populates="ticket", uselist=False, cascade="all, delete-orphan")
    handover_record = relationship("HandoverRecord", back_populates="ticket", uselist=False, cascade="all, delete-orphan")
    message_logs = relationship("MessageDeliveryLog", back_populates="ticket", cascade="all, delete-orphan")
    predictions = relationship("PredictionResult", back_populates="ticket", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="ticket", cascade="all, delete-orphan")
    otp_verifications = relationship("OtpVerification", back_populates="ticket", cascade="all, delete-orphan")


class VehicleInspection(Base):
    __tablename__ = "vehicle_inspections"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    inspection_type = Column(String(16), nullable=False, index=True)  # ENTRY or EXIT
    employee_id = Column(String(40), nullable=True)
    employee_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(24), default="in_progress")  # in_progress, completed, confirmed
    quality_summary = Column(Text, nullable=True)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="inspections")
    images = relationship("VehicleImage", back_populates="inspection")


class VehicleImage(Base):
    __tablename__ = "vehicle_images"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False)
    inspection_id = Column(Integer, ForeignKey("vehicle_inspections.id", ondelete="SET NULL"), nullable=True, index=True)
    inspection_type = Column(String(16), default="ENTRY", nullable=True)  # ENTRY, EXIT
    phase = Column(String(30), default="before_parking", nullable=False)  # before_parking / check_in, after_handover / check_out
    angle = Column(String(40), default="front", nullable=False)     # front, rear, left, right, bonnet_windshield, wheels_tyres, interior, damage
    file_path = Column(String(500), nullable=False)
    storage_backend = Column(String(30), default="local")
    employee_id = Column(String(40), nullable=True)
    employee_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    quality_score = Column(Float, nullable=True)
    quality_status = Column(String(30), nullable=True)  # good, blurry, too_dark, overexposed
    capture_warnings = Column(Text, nullable=True)
    damage_notes = Column(Text, nullable=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="images")
    vehicle = relationship("Vehicle", back_populates="images")
    inspection = relationship("VehicleInspection", back_populates="images")
    damage_reports = relationship("DamageReport", back_populates="image")


class DamageComparisonReport(Base):
    __tablename__ = "damage_comparison_reports"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    entry_inspection_id = Column(Integer, ForeignKey("vehicle_inspections.id", ondelete="SET NULL"), nullable=True)
    exit_inspection_id = Column(Integer, ForeignKey("vehicle_inspections.id", ondelete="SET NULL"), nullable=True)
    overall_status = Column(String(45), default="NO NEW DAMAGE DETECTED", nullable=False)
    existing_damages_json = Column(Text, nullable=True)
    new_damages_json = Column(Text, nullable=True)
    uncertain_items_json = Column(Text, nullable=True)
    unchanged_parts_json = Column(Text, nullable=True)
    evidence_pairs_json = Column(Text, nullable=True)
    report_text = Column(Text, nullable=False)
    confirmed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    confirmed_by_employee_id = Column(String(40), nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    employee_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class DamageReport(Base):
    __tablename__ = "damage_reports"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False)
    image_id = Column(Integer, ForeignKey("vehicle_images.id", ondelete="SET NULL"), nullable=True)
    phase = Column(String(20), default="check_in", nullable=False)  # check_in, check_out
    angle = Column(String(40), default="front")
    vehicle_part = Column(String(60), nullable=True, index=True)
    damage_type = Column(String(40), default="scratch")            # 9 standardized damage categories
    severity = Column(String(20), default="minor")                 # minor, moderate, severe
    confidence_score = Column(Float, default=0.85)
    part_confidence = Column(Float, nullable=True)
    bounding_box = Column(Text, nullable=True)                     # JSON {x, y, w, h}
    damage_coordinates = Column(Text, nullable=True)               # JSON normalized {x_center, y_center, w_norm, h_norm}
    segmentation_mask = Column(Text, nullable=True)                # Optional JSON polygon
    is_new_damage = Column(Boolean, default=False)
    classification_status = Column(String(40), default="EXISTING DAMAGE")  # EXISTING DAMAGE, POSSIBLE NEW DAMAGE, NO NEW DAMAGE DETECTED, UNCERTAIN / NEEDS MANUAL REVIEW
    detection_method = Column(String(50), default="OPENCV_CV_PIPELINE")
    annotated_image_path = Column(String(255), nullable=True)
    comparison_summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="damage_reports")
    image = relationship("VehicleImage", back_populates="damage_reports")


class GpsTracking(Base):
    __tablename__ = "gps_tracking"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    speed_kmh = Column(Float, default=0.0)
    heading = Column(Float, default=0.0)
    accuracy_meters = Column(Float, nullable=True)
    distance_from_hub_meters = Column(Float, nullable=True)
    distance_delta_meters = Column(Float, nullable=True)
    is_moving = Column(Boolean, default=False)
    is_in_geofence = Column(Boolean, default=True)
    is_simulated = Column(Boolean, default=False)
    source = Column(String(30), default="android_gps")
    recorded_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="gps_logs")
    vehicle = relationship("Vehicle", back_populates="gps_logs")


class SecurityAlert(Base):
    __tablename__ = "security_alerts"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=True, index=True)
    alert_type = Column(String(50), nullable=False)
    severity = Column(String(20), default="warning")  # normal, warning, critical
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    last_latitude = Column(Float, nullable=True)
    last_longitude = Column(Float, nullable=True)
    speed_kmh = Column(Float, nullable=True)
    distance_travelled_meters = Column(Float, nullable=True)
    status = Column(String(20), default="warning", index=True)  # normal, warning, critical, resolved
    resolved_by = Column(String(100), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="security_alerts")
    vehicle = relationship("Vehicle", back_populates="alerts")


class RetrievalRequest(Base):
    __tablename__ = "retrieval_requests"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), unique=True, nullable=False)
    customer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    requester_phone = Column(String(30), nullable=True)
    assigned_staff_id = Column(Integer, ForeignKey("valet_staff.id", ondelete="SET NULL"), nullable=True)
    requested_at = Column(DateTime, default=datetime.utcnow)
    accepted_at = Column(DateTime, nullable=True)
    ready_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    estimated_retrieval_mins = Column(Float, default=6.5)
    actual_retrieval_mins = Column(Float, nullable=True)
    priority_score = Column(Float, default=1.0)
    priority_level = Column(String(20), default="Normal")
    status = Column(String(30), default="queued")  # queued, preparing, ready, delivered
    customer_notes = Column(Text, nullable=True)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="retrieval_request")


class HandoverRecord(Base):
    __tablename__ = "handover_records"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), unique=True, nullable=False)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False)
    customer_name = Column(String(150), nullable=False)
    customer_phone = Column(String(30), nullable=True)
    staff_id = Column(Integer, ForeignKey("valet_staff.id", ondelete="SET NULL"), nullable=True)
    valet_employee_id = Column(String(40), nullable=True)
    verified_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    otp_id = Column(Integer, ForeignKey("otp_verifications.id", ondelete="SET NULL"), nullable=True)
    otp_verified = Column(Boolean, default=True)
    handover_status = Column(String(30), default="completed")
    verification_method = Column(String(30), default="otp")  # otp, management_fallback
    verified_code = Column(String(60), nullable=True)
    released_slot_number = Column(String(30), nullable=True)
    checkin_time = Column(DateTime, nullable=True)
    otp_verified_at = Column(DateTime, nullable=True)
    handover_time = Column(DateTime, default=datetime.utcnow)
    total_duration_minutes = Column(Float, default=0.0)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="handover_record")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    receipt_number = Column(String(64), unique=True, index=True, nullable=False)
    amount = Column(Float, nullable=False)
    tax_amount = Column(Float, default=0.0)
    total_amount = Column(Float, nullable=False)
    currency = Column(String(10), default="INR")
    payment_method = Column(String(30), default="pending")  # razorpay, stripe, upi_terminal, cash_desk
    payment_status = Column(String(20), default="pending", index=True)  # pending, paid, failed, refunded
    provider = Column(String(30), default="unconfigured")
    provider_order_id = Column(String(128), nullable=True, index=True)
    provider_payment_id = Column(String(128), nullable=True)
    provider_signature = Column(String(256), nullable=True)
    gateway_verified = Column(Boolean, default=False)
    verified_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, nullable=True)
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="payments")


class OtpVerification(Base):
    __tablename__ = "otp_verifications"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=True, index=True)
    retrieval_request_id = Column(Integer, ForeignKey("retrieval_requests.id", ondelete="SET NULL"), nullable=True)
    otp_hash = Column(String(128), nullable=False)
    salt = Column(String(64), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    attempts_count = Column(Integer, default=0)
    max_attempts = Column(Integer, default=5)
    locked_until = Column(DateTime, nullable=True)
    status = Column(String(20), default="active", index=True)  # active, verified, used, expired, invalidated, locked, fallback_used
    delivery_channel = Column(String(20), default="digital_ticket")
    delivery_status = Column(String(30), default="pending")
    fallback_approved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    fallback_reason = Column(Text, nullable=True)
    verified_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="otp_verifications")


class GpsDevice(Base):
    __tablename__ = "gps_devices"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(50), unique=True, index=True, nullable=False)
    device_name = Column(String(100), nullable=False)
    status = Column(String(20), default="available")  # available, assigned
    assigned_ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="SET NULL"), nullable=True)
    assigned_vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True)
    last_seen_at = Column(DateTime, nullable=True)
    last_latitude = Column(Float, nullable=True)
    last_longitude = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class SecuritySetting(Base):
    __tablename__ = "security_settings"

    id = Column(Integer, primary_key=True, index=True)
    geofence_center_lat = Column(Float, default=27.4924)
    geofence_center_lng = Column(Float, default=77.6737)
    geofence_radius_meters = Column(Float, default=400.0)
    speed_limit_kmh = Column(Float, default=35.0)
    parked_drift_threshold_meters = Column(Float, default=35.0)
    max_excursion_meters = Column(Float, default=800.0)
    gps_disconnect_timeout_seconds = Column(Integer, default=180)
    require_staff_approval = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ArchivedDemoBackup(Base):
    __tablename__ = "archived_demo_backups"

    id = Column(Integer, primary_key=True, index=True)
    backup_tag = Column(String(100), nullable=False, index=True)
    table_name = Column(String(60), nullable=False)
    record_count = Column(Integer, default=0)
    payload_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class MessageDeliveryLog(Base):
    __tablename__ = "message_delivery_logs"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False)
    channel = Column(String(20), nullable=False)  # sms, whatsapp
    recipient_phone = Column(String(30), nullable=False)
    message_body = Column(Text, nullable=False)
    ticket_url = Column(String(500), nullable=False)
    provider = Column(String(30), default="dev_fallback")
    delivery_status = Column(String(30), default="simulated_dev")
    provider_message_id = Column(String(100), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="message_logs")


class PredictionResult(Base):
    __tablename__ = "prediction_results"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False)
    predicted_duration_minutes = Column(Float, nullable=False)
    baseline_duration_minutes = Column(Float, nullable=False)
    mae_margin = Column(Float, default=1.2)
    confidence_score = Column(Float, default=0.92)
    priority_recommendation = Column(String(30), default="Normal")
    model_version = Column(String(50), default="RandomForestRegressor_v1.0")
    features_snapshot = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="predictions")


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    employee_id = Column(Integer, ForeignKey("valet_staff.id", ondelete="SET NULL"), nullable=True)
    activity_type = Column(String(60), nullable=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(50), nullable=True)
    entity_id = Column(Integer, nullable=True)
    details = Column(Text, nullable=True)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    user = relationship("User", back_populates="activity_logs")
