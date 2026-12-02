import uuid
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
    role = Column(String(30), default="valet_staff", nullable=False)  # valet_staff, admin (legacy: customer)
    is_active = Column(Boolean, default=True)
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
    shift_status = Column(String(30), default="active")  # active, on_break, off_duty
    total_retrievals = Column(Integer, default=0)
    rating = Column(Float, default=4.9)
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


class ParkingSlot(Base):
    __tablename__ = "parking_slots"

    id = Column(Integer, primary_key=True, index=True)
    slot_number = Column(String(30), unique=True, index=True, nullable=False)
    zone_id = Column(Integer, ForeignKey("parking_zones.id", ondelete="SET NULL"), nullable=True)
    section = Column(String(30), default="A")  # Zone A, B, VIP, EV
    floor_level = Column(String(30), default="Ground")  # Ground, Basement 1, Basement 2
    slot_type = Column(String(30), default="Standard")  # Standard, VIP, EV, Oversized
    status = Column(String(30), default="available")  # available, occupied, reserved, maintenance
    distance_meters = Column(Float, default=50.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    zone = relationship("ParkingZone", back_populates="slots")
    tickets = relationship("ValetTicket", back_populates="parking_slot")


class ValetTicket(Base):
    __tablename__ = "valet_tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_uuid = Column(String(64), unique=True, index=True, default=lambda: str(uuid.uuid4()))
    customer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    walkin_customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    customer_name = Column(String(150), nullable=True)
    customer_phone = Column(String(30), nullable=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("valet_staff.id", ondelete="SET NULL"), nullable=True)
    slot_id = Column(Integer, ForeignKey("parking_slots.id", ondelete="SET NULL"), nullable=True)

    # Status: checked_in -> parked -> retrieval_requested -> in_retrieval (preparing) -> ready_for_pickup -> completed (handed_over)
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
    fee = Column(Float, default=25.0)
    payment_status = Column(String(20), default="unpaid")
    ticket_delivery_status = Column(String(30), default="pending")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    customer = relationship("User", back_populates="tickets", foreign_keys=[customer_id])
    walkin_customer = relationship("Customer", back_populates="tickets")
    vehicle = relationship("Vehicle", back_populates="tickets")
    staff = relationship("ValetStaff", back_populates="assigned_tickets", foreign_keys=[staff_id])
    parking_slot = relationship("ParkingSlot", back_populates="tickets")
    images = relationship("VehicleImage", back_populates="ticket", cascade="all, delete-orphan")
    damage_reports = relationship("DamageReport", back_populates="ticket", cascade="all, delete-orphan")
    gps_logs = relationship("GpsTracking", back_populates="ticket", cascade="all, delete-orphan")
    security_alerts = relationship("SecurityAlert", back_populates="ticket", cascade="all, delete-orphan")
    retrieval_request = relationship("RetrievalRequest", back_populates="ticket", uselist=False, cascade="all, delete-orphan")
    handover_record = relationship("HandoverRecord", back_populates="ticket", uselist=False, cascade="all, delete-orphan")
    message_logs = relationship("MessageDeliveryLog", back_populates="ticket", cascade="all, delete-orphan")
    predictions = relationship("PredictionResult", back_populates="ticket", cascade="all, delete-orphan")


class VehicleImage(Base):
    __tablename__ = "vehicle_images"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=True)
    phase = Column(String(20), default="check_in", nullable=False)  # check_in, check_out
    angle = Column(String(20), default="front", nullable=False)     # front, rear, left, right, interior
    file_path = Column(String(255), nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="images")
    vehicle = relationship("Vehicle", back_populates="images")
    damage_reports = relationship("DamageReport", back_populates="image")


class DamageReport(Base):
    __tablename__ = "damage_reports"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False)
    image_id = Column(Integer, ForeignKey("vehicle_images.id", ondelete="SET NULL"), nullable=True)
    phase = Column(String(20), default="check_in", nullable=False)  # check_in, check_out
    angle = Column(String(20), default="front")
    damage_type = Column(String(40), default="scratch")            # scratch, dent, crack, paint_peel
    severity = Column(String(20), default="minor")                 # minor, moderate, severe
    confidence_score = Column(Float, default=0.85)
    bounding_box = Column(Text, nullable=True)                     # JSON string
    is_new_damage = Column(Boolean, default=False)
    detection_method = Column(String(50), default="YOLOv8_CV_Hybrid")
    annotated_image_path = Column(String(255), nullable=True)
    comparison_summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="damage_reports")
    image = relationship("VehicleImage", back_populates="damage_reports")


class GpsTracking(Base):
    __tablename__ = "gps_tracking"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    speed_kmh = Column(Float, default=0.0)
    heading = Column(Float, default=0.0)
    is_in_geofence = Column(Boolean, default=True)
    is_simulated = Column(Boolean, default=True)
    recorded_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="gps_logs")
    vehicle = relationship("Vehicle", back_populates="gps_logs")


class SecurityAlert(Base):
    __tablename__ = "security_alerts"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=True)
    alert_type = Column(String(50), nullable=False)
    severity = Column(String(20), default="medium")
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    status = Column(String(20), default="active", index=True)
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
    verified_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verification_method = Column(String(30), default="pin")  # pin, qr, phone_last4
    verified_code = Column(String(30), nullable=True)
    released_slot_number = Column(String(30), nullable=True)
    checkin_time = Column(DateTime, nullable=True)
    handover_time = Column(DateTime, default=datetime.utcnow)
    total_duration_minutes = Column(Float, default=0.0)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="handover_record")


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
    action = Column(String(100), nullable=False)
    entity_type = Column(String(50), nullable=True)
    entity_id = Column(Integer, nullable=True)
    details = Column(Text, nullable=True)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    user = relationship("User", back_populates="activity_logs")
