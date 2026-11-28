import uuid
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime,
    ForeignKey, Text, Enum, Index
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
    role = Column(String(30), default="customer", nullable=False)  # customer, valet_staff, admin
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    vehicles = relationship("Vehicle", back_populates="customer", cascade="all, delete-orphan")
    tickets = relationship("ValetTicket", back_populates="customer", foreign_keys="ValetTicket.customer_id")
    staff_profile = relationship("ValetStaff", back_populates="user", uselist=False)
    activity_logs = relationship("ActivityLog", back_populates="user")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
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
    tickets = relationship("ValetTicket", back_populates="vehicle")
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


class ParkingSlot(Base):
    __tablename__ = "parking_slots"

    id = Column(Integer, primary_key=True, index=True)
    slot_number = Column(String(30), unique=True, index=True, nullable=False)
    section = Column(String(30), default="A")  # Zone A, B, VIP, EV
    floor_level = Column(String(30), default="Ground")  # Ground, B1, B2
    slot_type = Column(String(30), default="Standard")  # Standard, VIP, EV, Oversized
    status = Column(String(30), default="available")  # available, occupied, reserved, maintenance
    distance_meters = Column(Float, default=50.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    tickets = relationship("ValetTicket", back_populates="parking_slot")


class ValetTicket(Base):
    __tablename__ = "valet_tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_uuid = Column(String(64), unique=True, index=True, default=lambda: str(uuid.uuid4()))
    customer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("valet_staff.id", ondelete="SET NULL"), nullable=True)
    slot_id = Column(Integer, ForeignKey("parking_slots.id", ondelete="SET NULL"), nullable=True)

    # Status: requested -> checked_in -> parked -> retrieval_requested -> in_retrieval -> ready_for_pickup -> completed
    status = Column(String(30), default="requested", index=True, nullable=False)
    
    check_in_time = Column(DateTime, nullable=True)
    parked_time = Column(DateTime, nullable=True)
    retrieval_requested_time = Column(DateTime, nullable=True)
    check_out_time = Column(DateTime, nullable=True)

    qr_code_token = Column(String(128), unique=True, nullable=True)
    pin_code = Column(String(10), default="1234")
    estimated_wait_time_mins = Column(Float, default=8.0)
    fee = Column(Float, default=25.0)
    payment_status = Column(String(20), default="unpaid")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    customer = relationship("User", back_populates="tickets", foreign_keys=[customer_id])
    vehicle = relationship("Vehicle", back_populates="tickets")
    staff = relationship("ValetStaff", back_populates="assigned_tickets", foreign_keys=[staff_id])
    parking_slot = relationship("ParkingSlot", back_populates="tickets")
    images = relationship("VehicleImage", back_populates="ticket", cascade="all, delete-orphan")
    damage_reports = relationship("DamageReport", back_populates="ticket", cascade="all, delete-orphan")
    gps_logs = relationship("GpsTracking", back_populates="ticket", cascade="all, delete-orphan")
    security_alerts = relationship("SecurityAlert", back_populates="ticket", cascade="all, delete-orphan")
    retrieval_request = relationship("RetrievalRequest", back_populates="ticket", uselist=False, cascade="all, delete-orphan")
    predictions = relationship("PredictionResult", back_populates="ticket", cascade="all, delete-orphan")


class VehicleImage(Base):
    __tablename__ = "vehicle_images"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("valet_tickets.id", ondelete="CASCADE"), nullable=False)
    phase = Column(String(20), default="check_in", nullable=False)  # check_in, check_out
    angle = Column(String(20), default="front", nullable=False)     # front, rear, left, right
    file_path = Column(String(255), nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="images")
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
    bounding_box = Column(Text, nullable=True)                     # JSON string: {"x": 10, "y": 20, "w": 50, "h": 50}
    is_new_damage = Column(Boolean, default=False)                 # True if detected at checkout but absent at check-in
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
    alert_type = Column(String(50), nullable=False)  # geofence_breach, speed_violation, joyride_deviation, new_damage
    severity = Column(String(20), default="medium")  # low, medium, high, critical
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    status = Column(String(20), default="active", index=True)  # active, investigating, resolved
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
    customer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    assigned_staff_id = Column(Integer, ForeignKey("valet_staff.id", ondelete="SET NULL"), nullable=True)
    requested_at = Column(DateTime, default=datetime.utcnow)
    estimated_retrieval_mins = Column(Float, default=6.5)
    actual_retrieval_mins = Column(Float, nullable=True)
    priority_score = Column(Float, default=1.0)
    priority_level = Column(String(20), default="Normal")  # High, Medium, Normal
    status = Column(String(30), default="queued")          # queued, assigned, in_transit, ready, delivered
    customer_notes = Column(Text, nullable=True)

    # Relationships
    ticket = relationship("ValetTicket", back_populates="retrieval_request")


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
    features_snapshot = Column(Text, nullable=True)  # JSON string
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
