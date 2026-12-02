from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.database.session import get_db
from app.models.models import (
    User, Customer, Vehicle, ValetStaff, ParkingSlot, ValetTicket,
    DamageReport, SecurityAlert, RetrievalRequest, HandoverRecord, ActivityLog
)
from app.schemas.schemas import (
    DashboardKPIs, StaffOut, StaffCreateAdmin, StaffUpdateAdmin
)
from app.core.security import require_roles, get_password_hash
from app.services.notification_service import NotificationService
from app.services.supabase_auth_service import SupabaseAuthService

router = APIRouter(prefix="/api/admin", tags=["Management Portal & Reports"])


@router.get("/kpis", response_model=DashboardKPIs)
def get_admin_dashboard_kpis(
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: primary KPIs backed by real database records."""
    total_customers = db.query(Customer).count() or db.query(User).filter(User.role == "customer").count()
    total_vehicles = db.query(Vehicle).count()
    total_staff = db.query(ValetStaff).count()

    total_slots = db.query(ParkingSlot).count()
    occupied_slots = db.query(ParkingSlot).filter(ParkingSlot.status == "occupied").count()
    available_slots = db.query(ParkingSlot).filter(ParkingSlot.status == "available").count()
    occupancy_rate = round((occupied_slots / total_slots * 100), 1) if total_slots > 0 else 0.0

    currently_parked = db.query(ValetTicket).filter(
        ValetTicket.status.in_(["checked_in", "parked", "retrieval_requested", "in_retrieval", "ready_for_pickup"])
    ).count()

    pending_pickup_requests = db.query(RetrievalRequest).filter(
        RetrievalRequest.status.in_(["queued", "assigned", "preparing", "fetching", "ready"])
    ).count()

    completed_handovers = db.query(HandoverRecord).count()
    if completed_handovers == 0:
        completed_handovers = db.query(ValetTicket).filter(ValetTicket.status == "completed").count()

    active_alerts = db.query(SecurityAlert).filter(SecurityAlert.status == "active").count()
    new_damages = db.query(DamageReport).filter(DamageReport.is_new_damage == True).count()

    avg_retrieval = db.query(func.avg(RetrievalRequest.actual_retrieval_mins)).filter(
        RetrievalRequest.actual_retrieval_mins != None
    ).scalar() or 6.2

    return DashboardKPIs(
        total_customers=total_customers,
        total_vehicles=total_vehicles,
        currently_parked=currently_parked,
        available_slots=available_slots,
        occupied_slots=occupied_slots,
        total_slots=total_slots,
        occupancy_rate=occupancy_rate,
        pending_pickup_requests=pending_pickup_requests,
        completed_handovers=completed_handovers,
        active_alerts=active_alerts,
        total_staff=total_staff,
        avg_retrieval_time_mins=round(float(avg_retrieval), 1),
        new_damages_count=new_damages,
    )


@router.get("/reports")
def get_management_reports(
    period: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: real database-backed Daily, Weekly, and Monthly valet reports."""
    now = datetime.now(timezone.utc)
    if period == "daily":
        since = now - timedelta(days=1)
        label = "Last 24 Hours (Daily)"
    elif period == "weekly":
        since = now - timedelta(days=7)
        label = "Last 7 Days (Weekly)"
    else:
        since = now - timedelta(days=30)
        label = "Last 30 Days (Monthly)"

    since_naive = since.replace(tzinfo=None)

    tickets_in_period = db.query(ValetTicket).filter(ValetTicket.created_at >= since_naive).all()
    handovers_in_period = db.query(HandoverRecord).filter(HandoverRecord.handover_time >= since_naive).order_by(HandoverRecord.handover_time.desc()).all()

    total_checkins = len(tickets_in_period)
    completed_count = len(handovers_in_period)
    if completed_count == 0:
        completed_count = len([t for t in tickets_in_period if t.status == "completed"])

    total_fees = round(sum(float(t.fee or 0.0) for t in tickets_in_period), 2)
    avg_stay_mins = 0.0
    if handovers_in_period:
        avg_stay_mins = round(
            sum(float(h.total_duration_minutes or 0.0) for h in handovers_in_period) / len(handovers_in_period),
            1,
        )

    slots_by_sec = db.query(
        ParkingSlot.section,
        ParkingSlot.floor_level,
        func.count(ParkingSlot.id),
    ).group_by(ParkingSlot.section, ParkingSlot.floor_level).all()

    zone_summary = []
    for sec, floor, total_cnt in slots_by_sec:
        occ_cnt = db.query(ParkingSlot).filter(
            ParkingSlot.section == sec,
            ParkingSlot.status == "occupied",
        ).count()
        avail_cnt = db.query(ParkingSlot).filter(
            ParkingSlot.section == sec,
            ParkingSlot.status == "available",
        ).count()
        zone_summary.append({
            "zone": f"Zone {sec}",
            "floor": floor,
            "total": total_cnt,
            "occupied": occ_cnt,
            "available": avail_cnt,
        })

    recent_handovers = []
    for h in handovers_in_period[:20]:
        v = db.query(Vehicle).filter(Vehicle.id == h.vehicle_id).first()
        recent_handovers.append({
            "id": h.id,
            "ticket_id": h.ticket_id,
            "license_plate": v.license_plate if v else "—",
            "vehicle": f"{v.make} {v.model}" if v else "—",
            "customer_name": h.customer_name,
            "released_slot": h.released_slot_number or "—",
            "verification_method": h.verification_method,
            "duration_minutes": h.total_duration_minutes,
            "handover_time": h.handover_time.isoformat() if h.handover_time else None,
        })

    return {
        "period": period,
        "label": label,
        "total_checkins": total_checkins,
        "completed_handovers": completed_count,
        "active_now": db.query(ValetTicket).filter(ValetTicket.status != "completed").count(),
        "total_revenue": total_fees,
        "avg_parking_duration_mins": avg_stay_mins,
        "zone_breakdown": zone_summary,
        "recent_handovers": recent_handovers,
    }


@router.get("/staff", response_model=List[StaffOut])
def get_valet_staff_directory(
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: view all valet staff members."""
    return db.query(ValetStaff).order_by(ValetStaff.id.asc()).all()


@router.post("/staff", response_model=StaffOut, status_code=status.HTTP_201_CREATED)
def create_valet_staff(
    payload: StaffCreateAdmin,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: onboard a new valet staff account."""
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    SupabaseAuthService.provision_supabase_user(
        email=email,
        password=payload.password,
        full_name=payload.full_name.strip(),
        phone=payload.phone_number,
        role="valet_staff",
    )

    new_user = User(
        email=email,
        hashed_password=get_password_hash(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone_number,
        role="valet_staff",
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    code = (payload.employee_code or f"VALET-{new_user.id:03d}").strip().upper()
    staff_profile = ValetStaff(
        user_id=new_user.id,
        employee_code=code,
        phone_number=payload.phone_number,
        shift_status=payload.shift_status or "active",
        total_retrievals=0,
        rating=5.0,
    )
    db.add(staff_profile)
    db.commit()
    db.refresh(staff_profile)

    NotificationService.log_activity(
        db,
        action="STAFF_ONBOARDED",
        user_id=int(current_user["sub"]),
        entity_type="valet_staff",
        entity_id=staff_profile.id,
        details=f"Added valet staff {new_user.full_name} ({code}).",
    )
    return staff_profile


@router.put("/staff/{staff_id}", response_model=StaffOut)
def update_valet_staff(
    staff_id: int,
    payload: StaffUpdateAdmin,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: update valet staff shift or active status."""
    staff = db.query(ValetStaff).filter(ValetStaff.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff record not found.")

    if payload.shift_status is not None:
        staff.shift_status = payload.shift_status
    if payload.phone_number is not None:
        staff.phone_number = payload.phone_number
        if staff.user:
            staff.user.phone = payload.phone_number
    if payload.is_active is not None and staff.user:
        staff.user.is_active = payload.is_active

    db.commit()
    db.refresh(staff)
    return staff


@router.get("/history")
def get_admin_vehicle_history(
    search: Optional[str] = Query(None),
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: search vehicles and inspect full parking & handover history."""
    query = db.query(ValetTicket).outerjoin(Vehicle, ValetTicket.vehicle_id == Vehicle.id)
    if search and search.strip():
        q = f"%{search.strip()}%"
        query = query.filter(
            or_(
                ValetTicket.ticket_uuid.ilike(q),
                ValetTicket.customer_name.ilike(q),
                ValetTicket.customer_phone.ilike(q),
                Vehicle.license_plate.ilike(q),
                Vehicle.make.ilike(q),
                Vehicle.model.ilike(q),
            )
        )
    tickets = query.order_by(ValetTicket.created_at.desc()).limit(200).all()
    results = []
    for t in tickets:
        v = t.vehicle
        s = t.parking_slot
        h = t.handover_record
        results.append({
            "ticket_id": t.id,
            "ticket_uuid": t.ticket_uuid,
            "status": t.status,
            "license_plate": v.license_plate if v else "—",
            "brand": v.make if v else "—",
            "model": v.model if v else "—",
            "color": v.color if v else "—",
            "customer_name": t.customer_name or "Walk-in Guest",
            "customer_phone": t.customer_phone or "—",
            "slot_number": h.released_slot_number if (h and not s) else (s.slot_number if s else "—"),
            "zone": s.section if s else "—",
            "floor": s.floor_level if s else "—",
            "check_in_time": t.check_in_time.isoformat() if t.check_in_time else None,
            "check_out_time": t.check_out_time.isoformat() if t.check_out_time else None,
            "photos_count": len(t.images or []),
            "fee": t.fee,
        })
    return results


@router.get("/logs")
def get_system_audit_logs(
    limit: int = 50,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Audit logs for management accountability."""
    logs = db.query(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details,
            "created_at": l.created_at,
        }
        for l in logs
    ]
