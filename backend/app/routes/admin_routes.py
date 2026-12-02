from datetime import datetime, timedelta, timezone, date
from typing import List, Optional
import calendar
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.database.session import get_db
from app.models.models import (
    User, Customer, Vehicle, ValetStaff, ParkingZone, ParkingSlot, ValetTicket,
    DamageReport, SecurityAlert, RetrievalRequest, HandoverRecord, ActivityLog, Payment
)
from app.schemas.schemas import (
    DashboardKPIs, StaffOut, StaffCreateAdmin, StaffUpdateAdmin
)
from app.core.config import settings
from app.core.security import require_roles, get_password_hash
from app.services.notification_service import NotificationService
from app.services.supabase_auth_service import SupabaseAuthService
from app.database.init_db import cleanup_demo_data

router = APIRouter(prefix="/api/admin", tags=["Management Portal & Reports"])


def _calc_paid_revenue(db: Session, start_utc: Optional[datetime] = None, end_utc: Optional[datetime] = None) -> float:
    """
    Calculates actual revenue from verified/successful paid records only.
    Sums Payment rows with payment_status == 'paid', plus legacy paid ValetTicket rows
    that predate the Payment table (never double-counting).
    """
    pay_q = db.query(Payment).filter(Payment.payment_status == "paid")
    if start_utc and end_utc:
        pay_q = pay_q.filter(
            func.coalesce(Payment.paid_at, Payment.created_at) >= start_utc,
            func.coalesce(Payment.paid_at, Payment.created_at) < end_utc,
        )
    payments = pay_q.all()
    paid_ticket_ids = {p.ticket_id for p in payments}
    total = sum(float(p.total_amount or 0.0) for p in payments)

    # Legacy completed+paid tickets with no Payment row
    legacy_q = db.query(ValetTicket).filter(ValetTicket.payment_status == "paid")
    if paid_ticket_ids:
        legacy_q = legacy_q.filter(~ValetTicket.id.in_(paid_ticket_ids))
    if start_utc and end_utc:
        legacy_q = legacy_q.filter(
            func.coalesce(ValetTicket.check_out_time, ValetTicket.created_at) >= start_utc,
            func.coalesce(ValetTicket.check_out_time, ValetTicket.created_at) < end_utc,
        )
    for t in legacy_q.all():
        total += float(t.fee or 0.0)

    return round(total, 2)


@router.get("/kpis", response_model=DashboardKPIs)
def get_admin_dashboard_kpis(
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: primary KPIs strictly calculated from real database records."""
    total_customers = db.query(Customer).count()
    total_vehicles = db.query(Vehicle).count()

    active_staff = (
        db.query(ValetStaff)
        .join(User, ValetStaff.user_id == User.id)
        .filter(User.is_active == True, ValetStaff.shift_status == "active")
        .count()
    )
    total_staff = db.query(ValetStaff).count()

    # Active zone filtering
    active_slots_q = (
        db.query(ParkingSlot)
        .outerjoin(ParkingZone, ParkingSlot.zone_id == ParkingZone.id)
        .filter(or_(ParkingSlot.zone_id == None, ParkingZone.is_active == True))
    )
    total_slots = active_slots_q.count()
    occupied_slots = active_slots_q.filter(ParkingSlot.status == "occupied").count()
    maintenance_slots = active_slots_q.filter(ParkingSlot.status == "maintenance").count()
    active_total_slots = max(0, total_slots - maintenance_slots)
    available_slots = max(0, active_total_slots - occupied_slots)
    occupancy_rate = round((occupied_slots / active_total_slots * 100), 1) if active_total_slots > 0 else 0.0

    currently_parked = db.query(ValetTicket).filter(
        ValetTicket.status.in_(["checked_in", "parked", "retrieval_requested", "in_retrieval", "ready_for_pickup"])
    ).count()

    pending_pickup_requests = db.query(RetrievalRequest).filter(
        RetrievalRequest.status.in_(["queued", "locating", "assigned", "preparing", "fetching", "on_the_way", "ready"])
    ).count()

    completed_handovers = db.query(HandoverRecord).count()
    total_revenue = _calc_paid_revenue(db)

    avg_stay = db.query(func.avg(HandoverRecord.total_duration_minutes)).filter(
        HandoverRecord.total_duration_minutes != None
    ).scalar() or 0.0

    avg_retrieval = db.query(func.avg(RetrievalRequest.actual_retrieval_mins)).filter(
        RetrievalRequest.status == "delivered",
        RetrievalRequest.actual_retrieval_mins != None,
    ).scalar() or 0.0

    active_alerts = db.query(SecurityAlert).filter(SecurityAlert.status != "resolved").count()
    new_damages = db.query(DamageReport).filter(DamageReport.is_new_damage == True).count()

    return DashboardKPIs(
        total_customers=total_customers,
        total_vehicles=total_vehicles,
        currently_parked=currently_parked,
        available_slots=available_slots,
        occupied_slots=occupied_slots,
        maintenance_slots=maintenance_slots,
        total_slots=total_slots,
        active_total_slots=active_total_slots,
        occupancy_rate=occupancy_rate,
        pending_pickup_requests=pending_pickup_requests,
        completed_handovers=completed_handovers,
        total_revenue=total_revenue,
        avg_stay_duration_mins=round(float(avg_stay), 1),
        avg_retrieval_time_mins=round(float(avg_retrieval), 1),
        active_alerts=active_alerts,
        total_staff=total_staff,
        active_staff=active_staff,
        new_damages_count=new_damages,
    )


def _compute_calendar_window(period: str, date_str: Optional[str], tz_offset_minutes: int):
    tz = timezone(timedelta(minutes=tz_offset_minutes))
    if date_str:
        try:
            target_date = date.fromisoformat(date_str.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date_str format. Use YYYY-MM-DD.")
    else:
        target_date = datetime.now(tz).date()

    if period == "daily":
        start_local = datetime(target_date.year, target_date.month, target_date.day, 0, 0, 0, tzinfo=tz)
        end_local = start_local + timedelta(days=1)
        label = f"Daily • {target_date.strftime('%d %b %Y')}"
    elif period == "weekly":
        week_start_date = target_date - timedelta(days=target_date.weekday())
        week_end_date = week_start_date + timedelta(days=6)
        start_local = datetime(week_start_date.year, week_start_date.month, week_start_date.day, 0, 0, 0, tzinfo=tz)
        end_local = start_local + timedelta(days=7)
        label = f"Weekly • {week_start_date.strftime('%d %b')} – {week_end_date.strftime('%d %b %Y')}"
    else:
        _, last_day = calendar.monthrange(target_date.year, target_date.month)
        start_local = datetime(target_date.year, target_date.month, 1, 0, 0, 0, tzinfo=tz)
        end_local = start_local + timedelta(days=last_day)
        label = f"Monthly • {target_date.strftime('%B %Y')}"

    start_utc_naive = start_local.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc_naive = end_local.astimezone(timezone.utc).replace(tzinfo=None)
    return start_utc_naive, end_utc_naive, label, target_date.isoformat()


@router.get("/reports")
def get_management_reports(
    period: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    date_str: Optional[str] = Query(None, description="Calendar reference YYYY-MM-DD"),
    tz_offset_minutes: int = Query(settings.FACILITY_TZ_OFFSET_MINUTES),
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """
    Management-only: calendar-accurate Daily, Weekly, and Monthly valet reports
    using facility timezone boundaries and verified payment receipts.
    """
    start_utc, end_utc, label, resolved_date = _compute_calendar_window(period, date_str, tz_offset_minutes)

    tickets_in_period = (
        db.query(ValetTicket)
        .filter(
            func.coalesce(ValetTicket.check_in_time, ValetTicket.created_at) >= start_utc,
            func.coalesce(ValetTicket.check_in_time, ValetTicket.created_at) < end_utc,
        )
        .all()
    )

    handovers_in_period = (
        db.query(HandoverRecord)
        .filter(
            HandoverRecord.handover_time >= start_utc,
            HandoverRecord.handover_time < end_utc,
        )
        .order_by(HandoverRecord.handover_time.desc())
        .all()
    )

    pickups_in_period = (
        db.query(RetrievalRequest)
        .filter(
            RetrievalRequest.requested_at >= start_utc,
            RetrievalRequest.requested_at < end_utc,
        )
        .count()
    )

    total_checkins = len(tickets_in_period)
    completed_count = len(handovers_in_period)
    currently_parked_from_period = len([
        t for t in tickets_in_period
        if t.status in ("checked_in", "parked", "retrieval_requested", "in_retrieval", "ready_for_pickup")
    ])
    currently_parked_now = db.query(ValetTicket).filter(
        ValetTicket.status.in_(["checked_in", "parked", "retrieval_requested", "in_retrieval", "ready_for_pickup"])
    ).count()

    total_revenue_inr = _calc_paid_revenue(db, start_utc, end_utc)

    avg_stay_mins = 0.0
    if handovers_in_period:
        avg_stay_mins = round(
            sum(float(h.total_duration_minutes or 0.0) for h in handovers_in_period) / len(handovers_in_period),
            1,
        )

    # Zone occupancy across active zones
    zones = db.query(ParkingZone).order_by(ParkingZone.code).all()
    zone_summary = []
    for z in zones:
        slots = db.query(ParkingSlot).filter(ParkingSlot.zone_id == z.id).all()
        total_cnt = len(slots)
        occ_cnt = len([s for s in slots if s.status == "occupied"])
        avail_cnt = len([s for s in slots if s.status == "available"])
        maint_cnt = len([s for s in slots if s.status == "maintenance"])
        zone_summary.append({
            "zone": f"Zone {z.code} ({z.name})",
            "code": z.code,
            "floor": z.floor_level,
            "is_active": z.is_active,
            "total": total_cnt,
            "occupied": occ_cnt,
            "available": avail_cnt,
            "maintenance": maint_cnt,
        })

    # Staff activity within period
    staff_members = db.query(ValetStaff).order_by(ValetStaff.id.asc()).all()
    staff_activity = []
    for sp in staff_members:
        checkins_by_staff = len([t for t in tickets_in_period if t.staff_id == sp.id])
        handovers_by_staff = len([h for h in handovers_in_period if h.staff_id == sp.id])
        staff_activity.append({
            "staff_id": sp.id,
            "employee_code": sp.employee_code,
            "full_name": sp.user.full_name if sp.user else sp.employee_code,
            "shift_status": sp.shift_status,
            "checkins_handled": checkins_by_staff,
            "handovers_completed": handovers_by_staff,
        })

    recent_handovers = []
    for h in handovers_in_period[:25]:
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
        "date_str": resolved_date,
        "label": label,
        "total_checkins": total_checkins,
        "completed_handovers": completed_count,
        "currently_parked": currently_parked_from_period,
        "currently_parked_now": currently_parked_now,
        "pickup_requests": pickups_in_period,
        "total_revenue": total_revenue_inr,
        "currency": "INR",
        "avg_parking_duration_mins": avg_stay_mins,
        "zone_breakdown": zone_summary,
        "staff_activity": staff_activity,
        "recent_handovers": recent_handovers,
    }


@router.get("/staff", response_model=List[StaffOut])
def get_valet_staff_directory(
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: view all valet staff members including private compensation/notes."""
    return db.query(ValetStaff).order_by(ValetStaff.id.asc()).all()


@router.post("/staff", response_model=StaffOut, status_code=status.HTTP_201_CREATED)
def create_valet_staff(
    payload: StaffCreateAdmin,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: onboard a new valet staff account."""
    email = payload.email.lower().strip()
    if db.query(User).filter(func.lower(User.email) == email).first():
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
        is_super_admin=False,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    code = (payload.employee_code or f"VALET-{new_user.id:03d}").strip().upper()
    if db.query(ValetStaff).filter(func.lower(ValetStaff.employee_code) == code.lower()).first():
        code = f"VALET-{new_user.id:04d}"

    staff_profile = ValetStaff(
        user_id=new_user.id,
        employee_code=code,
        phone_number=payload.phone_number,
        shift_status=payload.shift_status or "active",
        department=payload.department or "Valet Operations",
        salary_inr=payload.salary_inr,
        private_notes=payload.private_notes,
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
    """Management-only: update valet staff profile, shift, salary/notes, or active status."""
    staff = db.query(ValetStaff).filter(ValetStaff.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff record not found.")

    if payload.full_name is not None and staff.user:
        staff.user.full_name = payload.full_name.strip()
    if payload.shift_status is not None:
        staff.shift_status = payload.shift_status
    if payload.phone_number is not None:
        staff.phone_number = payload.phone_number
        if staff.user:
            staff.user.phone = payload.phone_number
    if payload.department is not None:
        staff.department = payload.department
    if payload.salary_inr is not None:
        staff.salary_inr = payload.salary_inr
    if payload.private_notes is not None:
        staff.private_notes = payload.private_notes
    if payload.is_active is not None and staff.user:
        if staff.user.role == "admin":
            raise HTTPException(status_code=400, detail="Cannot deactivate the Super Admin account.")
        staff.user.is_active = payload.is_active

    db.commit()
    db.refresh(staff)
    NotificationService.log_activity(
        db,
        action="STAFF_UPDATED",
        user_id=int(current_user["sub"]),
        entity_type="valet_staff",
        entity_id=staff.id,
        details=f"Updated staff {staff.employee_code} (active={staff.user.is_active if staff.user else True}, shift={staff.shift_status}).",
    )
    return staff


@router.delete("/staff/{staff_id}")
def delete_valet_staff(
    staff_id: int,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: safely remove a valet staff account while preserving historical tickets."""
    staff = db.query(ValetStaff).filter(ValetStaff.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff record not found.")
    user = staff.user
    if user and user.role == "admin":
        raise HTTPException(status_code=400, detail="Cannot remove the Super Admin account.")

    # Detach historical operational references cleanly before removal
    for t in db.query(ValetTicket).filter(ValetTicket.staff_id == staff.id).all():
        t.staff_id = None
    for rr in db.query(RetrievalRequest).filter(RetrievalRequest.assigned_staff_id == staff.id).all():
        rr.assigned_staff_id = None
    for hr in db.query(HandoverRecord).filter(HandoverRecord.staff_id == staff.id).all():
        hr.staff_id = None
    db.commit()

    code = staff.employee_code
    name = user.full_name if user else code
    db.delete(staff)
    if user:
        db.delete(user)
    db.commit()

    NotificationService.log_activity(
        db,
        action="STAFF_REMOVED",
        user_id=int(current_user["sub"]),
        entity_type="valet_staff",
        entity_id=staff_id,
        details=f"Removed valet staff {name} ({code}).",
    )
    return {"message": f"Staff member {name} ({code}) removed cleanly."}


@router.post("/cleanup-demo")
def trigger_demo_cleanup(
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: archives & removes any remaining demo/orphan records safely."""
    res = cleanup_demo_data(db, force=True)
    return {"message": "Demo data archived and cleaned cleanly.", "summary": res}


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
            "public_access_token": t.public_access_token,
            "status": t.status,
            "payment_status": t.payment_status,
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
    limit: int = 80,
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
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]
