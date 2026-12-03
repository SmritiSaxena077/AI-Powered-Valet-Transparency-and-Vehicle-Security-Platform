from datetime import datetime, timedelta, timezone, date
from typing import List, Optional
import calendar
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.database.session import get_db
from app.models.models import (
    User, Customer, Vehicle, ValetStaff, ParkingZone, ParkingSlot, ValetTicket,
    DamageReport, SecurityAlert, RetrievalRequest, HandoverRecord, ActivityLog,
    Payment, SecuritySetting, OtpVerification
)
from app.schemas.schemas import (
    DashboardKPIs, StaffCreateAdmin, StaffUpdateAdmin
)
from app.core.config import settings
from app.core.security import require_roles, get_password_hash
from app.services.notification_service import NotificationService
from app.services.otp_service import sync_expiry_if_needed
from app.services.supabase_auth_service import SupabaseAuthService
from app.database.init_db import cleanup_demo_data

router = APIRouter(prefix="/api/admin", tags=["Super Admin Management Portal"])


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


@router.get("/kpis", response_model=DashboardKPIs)
def get_admin_dashboard_kpis(
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: primary KPIs, period revenues, and 7-day chart series from real database records."""
    total_customers = db.query(Customer).count()
    total_vehicles = db.query(Vehicle).count()

    staff_rows = db.query(ValetStaff).all()
    total_staff = len(staff_rows)
    active_staff = 0
    pending_approvals = 0
    for sp in staff_rows:
        st = (sp.user.account_status if sp.user and sp.user.account_status else sp.account_status or "active").lower()
        if st == "pending":
            pending_approvals += 1
        elif st == "active" and (sp.user is None or sp.user.is_active):
            active_staff += 1

    active_slots_q = (
        db.query(ParkingSlot)
        .outerjoin(ParkingZone, ParkingSlot.zone_id == ParkingZone.id)
        .filter(or_(ParkingSlot.zone_id == None, ParkingZone.is_active == True))
    )
    all_active_slots = active_slots_q.order_by(ParkingSlot.section.asc(), ParkingSlot.slot_number.asc()).all()
    total_slots = len(all_active_slots)
    occupied_slots = len([s for s in all_active_slots if s.status == "occupied"])
    maintenance_slots = len([s for s in all_active_slots if s.status == "maintenance"])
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

    d_start, d_end, _, _ = _compute_calendar_window("daily", None, settings.FACILITY_TZ_OFFSET_MINUTES)
    w_start, w_end, _, _ = _compute_calendar_window("weekly", None, settings.FACILITY_TZ_OFFSET_MINUTES)
    m_start, m_end, _, _ = _compute_calendar_window("monthly", None, settings.FACILITY_TZ_OFFSET_MINUTES)

    daily_revenue = _calc_paid_revenue(db, d_start, d_end)
    weekly_revenue = _calc_paid_revenue(db, w_start, w_end)
    monthly_revenue = _calc_paid_revenue(db, m_start, m_end)

    avg_stay = db.query(func.avg(HandoverRecord.total_duration_minutes)).filter(
        HandoverRecord.total_duration_minutes != None
    ).scalar() or 0.0

    avg_retrieval = db.query(func.avg(RetrievalRequest.actual_retrieval_mins)).filter(
        RetrievalRequest.status == "delivered",
        RetrievalRequest.actual_retrieval_mins != None,
    ).scalar() or 0.0

    active_alerts = db.query(SecurityAlert).filter(SecurityAlert.status != "resolved").count()
    new_damages = db.query(DamageReport).filter(DamageReport.is_new_damage == True).count()

    # Real 7-day operational chart series from Supabase records
    tz = timezone(timedelta(minutes=settings.FACILITY_TZ_OFFSET_MINUTES))
    today_local = datetime.now(tz).date()
    series = []
    for offset in range(6, -1, -1):
        day_d = today_local - timedelta(days=offset)
        day_start, day_end, _, _ = _compute_calendar_window("daily", day_d.isoformat(), settings.FACILITY_TZ_OFFSET_MINUTES)
        day_checkins = db.query(ValetTicket).filter(
            func.coalesce(ValetTicket.check_in_time, ValetTicket.created_at) >= day_start,
            func.coalesce(ValetTicket.check_in_time, ValetTicket.created_at) < day_end,
        ).count()
        day_rev = _calc_paid_revenue(db, day_start, day_end)
        series.append({
            "date": day_d.isoformat(),
            "day": day_d.strftime("%a"),
            "checkins": day_checkins,
            "revenue": day_rev,
        })

    slot_preview = [
        {
            "id": s.id,
            "slot_number": s.slot_number,
            "section": s.section,
            "status": s.status,
        }
        for s in all_active_slots[:24]
    ]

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
        daily_revenue=daily_revenue,
        weekly_revenue=weekly_revenue,
        monthly_revenue=monthly_revenue,
        avg_stay_duration_mins=round(float(avg_stay), 1),
        avg_retrieval_time_mins=round(float(avg_retrieval), 1),
        active_alerts=active_alerts,
        total_staff=total_staff,
        active_staff=active_staff,
        pending_approvals=pending_approvals,
        new_damages_count=new_damages,
        daily_checkins_series=series,
        slot_map_preview=slot_preview,
    )


@router.get("/reports")
def get_management_reports(
    period: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    date_str: Optional[str] = Query(None, description="Calendar reference YYYY-MM-DD"),
    tz_offset_minutes: int = Query(settings.FACILITY_TZ_OFFSET_MINUTES),
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: calendar-accurate Daily, Weekly, and Monthly valet reports."""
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
            "account_status": (sp.user.account_status if sp.user else sp.account_status) or "active",
            "checkins_handled": checkins_by_staff,
            "handovers_completed": handovers_by_staff,
        })

    recent_handovers = []
    for h in handovers_in_period[:25]:
        v = db.query(Vehicle).filter(Vehicle.id == h.vehicle_id).first()
        emp = db.query(ValetStaff).filter(ValetStaff.id == h.staff_id).first() if h.staff_id else None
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
            "handled_by": emp.user.full_name if (emp and emp.user) else (emp.employee_code if emp else "—"),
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


def _serialize_staff_detail(sp: ValetStaff, db: Session) -> dict:
    u = sp.user
    acct_st = (u.account_status if u and u.account_status else sp.account_status or ("active" if (not u or u.is_active) else "deactivated"))
    total_checkins = db.query(ValetTicket).filter(ValetTicket.staff_id == sp.id).count()
    total_handovers = db.query(HandoverRecord).filter(HandoverRecord.staff_id == sp.id).count()
    latest_act = (
        db.query(ActivityLog)
        .filter(or_(ActivityLog.employee_id == sp.id, ActivityLog.user_id == sp.user_id))
        .order_by(ActivityLog.created_at.desc())
        .first()
    )
    return {
        "id": sp.id,
        "user_id": sp.user_id,
        "employee_code": sp.employee_code,
        "employee_id": sp.employee_code,
        "full_name": u.full_name if u else sp.employee_code,
        "email": u.email if u else "",
        "phone_number": sp.phone_number or (u.phone if u else None),
        "account_status": acct_st,
        "is_active": bool(u.is_active) if u else (acct_st == "active"),
        "assigned_zone": sp.assigned_zone,
        "shift_status": sp.shift_status,
        "department": sp.department or "Valet Operations",
        "salary_inr": sp.salary_inr,
        "private_notes": sp.private_notes,
        "registration_date": (u.created_at or sp.created_at).isoformat() if (u or sp.created_at) else None,
        "last_login": u.last_login.isoformat() if (u and u.last_login) else None,
        "last_active_at": u.last_active_at.isoformat() if (u and u.last_active_at) else None,
        "total_checkins": total_checkins,
        "total_handovers": total_handovers,
        "total_retrievals": total_handovers,
        "rating": sp.rating,
        "current_activity": latest_act.details if latest_act else "No operations recorded yet",
        "current_activity_type": latest_act.activity_type or latest_act.action if latest_act else None,
        "current_activity_at": latest_act.created_at.isoformat() if (latest_act and latest_act.created_at) else None,
        "user": {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "phone": u.phone,
            "role": u.role,
            "account_status": acct_st,
            "is_active": u.is_active,
            "last_login": u.last_login.isoformat() if u.last_login else None,
            "last_active_at": u.last_active_at.isoformat() if u.last_active_at else None,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        } if u else None,
    }


@router.get("/staff")
def get_valet_staff_directory(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None),
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: Centralized Valet Staff Management directory with live metrics & activity."""
    query = db.query(ValetStaff).outerjoin(User, ValetStaff.user_id == User.id)
    if search and search.strip():
        q = f"%{search.strip()}%"
        query = query.filter(
            or_(
                ValetStaff.employee_code.ilike(q),
                User.full_name.ilike(q),
                User.email.ilike(q),
                User.phone.ilike(q),
            )
        )
    if status_filter and status_filter.strip() and status_filter != "all":
        query = query.filter(ValetStaff.account_status == status_filter.strip().lower())

    rows = query.order_by(ValetStaff.id.desc()).all()
    return [_serialize_staff_detail(sp, db) for sp in rows]


@router.get("/staff/{staff_id}/activity")
def get_staff_activity_profile(
    staff_id: int,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: view individual employee profile, login history, registered vehicles, and handovers."""
    sp = db.query(ValetStaff).filter(ValetStaff.id == staff_id).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Valet employee record not found.")

    profile = _serialize_staff_detail(sp, db)
    logs = (
        db.query(ActivityLog)
        .filter(or_(ActivityLog.employee_id == sp.id, ActivityLog.user_id == sp.user_id))
        .order_by(ActivityLog.created_at.desc())
        .limit(80)
        .all()
    )
    tickets = (
        db.query(ValetTicket)
        .filter(ValetTicket.staff_id == sp.id)
        .order_by(ValetTicket.created_at.desc())
        .limit(40)
        .all()
    )
    handovers = (
        db.query(HandoverRecord)
        .filter(HandoverRecord.staff_id == sp.id)
        .order_by(HandoverRecord.handover_time.desc())
        .limit(40)
        .all()
    )

    return {
        "employee": profile,
        "activity_history": [
            {
                "id": l.id,
                "activity_type": l.activity_type or l.action,
                "action": l.action,
                "details": l.details,
                "ip_address": l.ip_address,
                "timestamp": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ],
        "registered_vehicles": [
            {
                "ticket_id": t.id,
                "ticket_uuid": t.ticket_uuid,
                "license_plate": t.vehicle.license_plate if t.vehicle else "—",
                "vehicle": f"{t.vehicle.make} {t.vehicle.model}" if t.vehicle else "—",
                "customer_name": t.customer_name,
                "slot_number": t.parking_slot.slot_number if t.parking_slot else "—",
                "status": t.status,
                "check_in_time": t.check_in_time.isoformat() if t.check_in_time else None,
            }
            for t in tickets
        ],
        "completed_handovers": [
            {
                "handover_id": h.id,
                "ticket_id": h.ticket_id,
                "customer_name": h.customer_name,
                "released_slot": h.released_slot_number,
                "verification_method": h.verification_method,
                "handover_time": h.handover_time.isoformat() if h.handover_time else None,
            }
            for h in handovers
        ],
    }


@router.post("/staff", status_code=status.HTTP_201_CREATED)
def create_valet_staff(
    payload: StaffCreateAdmin,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: directly onboard & activate a new valet staff account."""
    email = payload.email.lower().strip()
    if email == settings.SUPER_ADMIN_EMAIL.strip().lower():
        raise HTTPException(status_code=400, detail="Cannot create a staff profile for the Super Admin email.")
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    code = (payload.employee_code or "").strip().upper()
    if code and db.query(ValetStaff).filter(func.lower(ValetStaff.employee_code) == code.lower()).first():
        raise HTTPException(status_code=400, detail=f"Employee ID '{code}' already exists.")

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
        account_status="active",
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    if not code:
        code = f"EMP-{new_user.id:03d}"

    staff_profile = ValetStaff(
        user_id=new_user.id,
        employee_code=code,
        phone_number=payload.phone_number,
        account_status="active",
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
        activity_type="MANAGEMENT_STAFF_CREATED",
        user_id=int(current_user["sub"]),
        employee_id=staff_profile.id,
        entity_type="valet_staff",
        entity_id=staff_profile.id,
        details=f"Super Admin onboarded valet staff {new_user.full_name} ({code}).",
    )
    return _serialize_staff_detail(staff_profile, db)


@router.put("/staff/{staff_id}/approve")
def approve_valet_staff(
    staff_id: int,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: approve a pending valet employee account."""
    staff = db.query(ValetStaff).filter(ValetStaff.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff record not found.")
    staff.account_status = "active"
    if staff.user:
        staff.user.account_status = "active"
        staff.user.is_active = True
    db.commit()
    db.refresh(staff)

    NotificationService.log_activity(
        db,
        action="STAFF_APPROVED",
        activity_type="APPROVAL",
        user_id=int(current_user["sub"]),
        employee_id=staff.id,
        entity_type="valet_staff",
        entity_id=staff.id,
        details=f"Approved Valet Staff {staff.user.full_name if staff.user else staff.employee_code} ({staff.employee_code}).",
    )
    return _serialize_staff_detail(staff, db)


@router.put("/staff/{staff_id}/deactivate")
def deactivate_valet_staff(
    staff_id: int,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: deactivate a valet employee account."""
    staff = db.query(ValetStaff).filter(ValetStaff.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff record not found.")
    if staff.user and staff.user.role in ("admin", "super_admin"):
        raise HTTPException(status_code=400, detail="Cannot deactivate the Super Admin.")
    staff.account_status = "deactivated"
    if staff.user:
        staff.user.account_status = "deactivated"
        staff.user.is_active = False
    db.commit()
    db.refresh(staff)

    NotificationService.log_activity(
        db,
        action="STAFF_DEACTIVATED",
        activity_type="DEACTIVATION",
        user_id=int(current_user["sub"]),
        employee_id=staff.id,
        entity_type="valet_staff",
        entity_id=staff.id,
        details=f"Deactivated Valet Staff {staff.user.full_name if staff.user else staff.employee_code} ({staff.employee_code}).",
    )
    return _serialize_staff_detail(staff, db)


@router.put("/staff/{staff_id}")
def update_valet_staff(
    staff_id: int,
    payload: StaffUpdateAdmin,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: update valet staff profile, shift, zone assignment, approval status, or compensation."""
    staff = db.query(ValetStaff).filter(ValetStaff.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff record not found.")

    if payload.full_name is not None and staff.user:
        staff.user.full_name = payload.full_name.strip()
    if payload.shift_status is not None:
        staff.shift_status = payload.shift_status
    if payload.assigned_zone is not None:
        staff.assigned_zone = payload.assigned_zone.strip().upper() or None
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

    if payload.account_status is not None:
        st = payload.account_status.strip().lower()
        if st not in ("pending", "active", "deactivated"):
            raise HTTPException(status_code=400, detail="Invalid account_status.")
        staff.account_status = st
        if staff.user:
            staff.user.account_status = st
            staff.user.is_active = (st == "active")
    elif payload.is_active is not None and staff.user:
        if staff.user.role in ("admin", "super_admin"):
            raise HTTPException(status_code=400, detail="Cannot deactivate the Super Admin account.")
        staff.user.is_active = payload.is_active
        staff.user.account_status = "active" if payload.is_active else "deactivated"
        staff.account_status = staff.user.account_status

    db.commit()
    db.refresh(staff)
    NotificationService.log_activity(
        db,
        action="STAFF_UPDATED",
        activity_type="STAFF_UPDATE",
        user_id=int(current_user["sub"]),
        employee_id=staff.id,
        entity_type="valet_staff",
        entity_id=staff.id,
        details=f"Updated {staff.employee_code} (status={staff.account_status}, shift={staff.shift_status}, zone={staff.assigned_zone}).",
    )
    return _serialize_staff_detail(staff, db)


@router.delete("/staff/{staff_id}")
def delete_valet_staff(
    staff_id: int,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: safely remove a valet staff account while preserving historical vehicle records."""
    staff = db.query(ValetStaff).filter(ValetStaff.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff record not found.")
    user = staff.user
    if user and user.role in ("admin", "super_admin"):
        raise HTTPException(status_code=400, detail="Cannot remove the Super Admin account.")

    for t in db.query(ValetTicket).filter(ValetTicket.staff_id == staff.id).all():
        t.staff_id = None
    for rr in db.query(RetrievalRequest).filter(RetrievalRequest.assigned_staff_id == staff.id).all():
        rr.assigned_staff_id = None
    for hr in db.query(HandoverRecord).filter(HandoverRecord.staff_id == staff.id).all():
        hr.staff_id = None
    for al in db.query(ActivityLog).filter(ActivityLog.employee_id == staff.id).all():
        al.employee_id = None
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
        activity_type="STAFF_REMOVED",
        user_id=int(current_user["sub"]),
        entity_type="valet_staff",
        entity_id=staff_id,
        details=f"Removed valet staff {name} ({code}).",
    )
    return {"message": f"Staff member {name} ({code}) removed cleanly."}


@router.get("/settings")
def get_management_settings(
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: retrieve staff approval policy & security settings."""
    cfg = db.query(SecuritySetting).first()
    return {
        "require_staff_approval": cfg.require_staff_approval if (cfg and cfg.require_staff_approval is not None) else settings.STAFF_APPROVAL_REQUIRED,
        "super_admin_email": settings.SUPER_ADMIN_EMAIL,
        "super_admin_name": settings.SUPER_ADMIN_NAME,
    }


@router.put("/settings")
def update_management_settings(
    payload: dict,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: toggle staff approval policy."""
    cfg = db.query(SecuritySetting).first()
    if not cfg:
        cfg = SecuritySetting(require_staff_approval=bool(payload.get("require_staff_approval", True)))
        db.add(cfg)
    elif "require_staff_approval" in payload:
        cfg.require_staff_approval = bool(payload["require_staff_approval"])
    db.commit()
    db.refresh(cfg)

    NotificationService.log_activity(
        db,
        action="MANAGEMENT_POLICY_UPDATED",
        activity_type="POLICY_CHANGE",
        user_id=int(current_user["sub"]),
        details=f"Set require_staff_approval={cfg.require_staff_approval}",
    )
    return {"require_staff_approval": cfg.require_staff_approval}


@router.post("/cleanup-demo")
def trigger_demo_cleanup(
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: archives & removes any remaining demo/orphan records safely."""
    res = cleanup_demo_data(db, force=True)
    return {"message": "Demo data archived and cleaned cleanly.", "summary": res}


@router.get("/history")
def get_admin_vehicle_history(
    search: Optional[str] = Query(None),
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Super Admin only: search vehicles and inspect full parking history with staff attribution."""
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
        reg_staff = t.staff
        ho_staff = db.query(ValetStaff).filter(ValetStaff.id == h.staff_id).first() if (h and h.staff_id) else None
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
            "registered_by_staff": (reg_staff.user.full_name if reg_staff.user else reg_staff.employee_code) if reg_staff else "—",
            "registered_by_code": reg_staff.employee_code if reg_staff else "—",
            "handed_over_by_staff": (ho_staff.user.full_name if ho_staff.user else ho_staff.employee_code) if ho_staff else "—",
        })
    return results


@router.get("/logs")
def get_system_audit_logs(
    limit: int = 80,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """Audit logs for Super Admin accountability."""
    logs = db.query(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "action": l.action,
            "activity_type": l.activity_type or l.action,
            "employee_id": l.employee_id,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


@router.get("/handovers")
def get_admin_handover_otp_monitor(
    limit: int = 60,
    current_user: dict = Depends(require_roles(["super_admin"])),
    db: Session = Depends(get_db)
):
    """
    Super Admin only: monitors pending pickup requests, OTP verification statuses,
    failed OTP attempts, valet employee attribution, and completed handovers.
    NEVER exposes any plaintext customer OTP values.
    """
    pending_pickups = db.query(RetrievalRequest).filter(
        RetrievalRequest.status != "delivered"
    ).count()
    completed_cnt = db.query(HandoverRecord).count()
    total_failed_attempts = db.query(func.coalesce(func.sum(OtpVerification.attempts_count), 0)).scalar() or 0
    verified_ready_cnt = db.query(OtpVerification).filter(OtpVerification.status == "verified").count()

    # Tickets that either have a pickup request, an OTP verification row, or a completed handover
    tickets = (
        db.query(ValetTicket)
        .filter(
            or_(
                ValetTicket.retrieval_request != None,
                ValetTicket.handover_record != None,
                ValetTicket.otp_verifications.any(),
            )
        )
        .order_by(ValetTicket.created_at.desc())
        .limit(limit)
        .all()
    )

    items = []
    for t in tickets:
        v = t.vehicle
        req = t.retrieval_request
        ho = t.handover_record
        latest_otp = (
            db.query(OtpVerification)
            .filter(OtpVerification.ticket_id == t.id)
            .order_by(OtpVerification.created_at.desc(), OtpVerification.id.desc())
            .first()
        )
        latest_otp = sync_expiry_if_needed(db, latest_otp)
        failed_for_ticket = (
            db.query(func.coalesce(func.sum(OtpVerification.attempts_count), 0))
            .filter(OtpVerification.ticket_id == t.id)
            .scalar()
        ) or 0

        emp_name = "—"
        if ho and ho.staff_id:
            sp = db.query(ValetStaff).filter(ValetStaff.id == ho.staff_id).first()
            if sp:
                emp_name = sp.user.full_name if sp.user else sp.employee_code
        elif req and req.assigned_staff_id:
            sp = db.query(ValetStaff).filter(ValetStaff.id == req.assigned_staff_id).first()
            if sp:
                emp_name = sp.user.full_name if sp.user else sp.employee_code
        elif t.staff:
            emp_name = t.staff.user.full_name if t.staff.user else t.staff.employee_code

        items.append({
            "ticket_id": t.id,
            "ticket_uuid": t.ticket_uuid,
            "vehicle_number": v.license_plate if v else "—",
            "vehicle_model": f"{v.make} {v.model}".strip() if v else "—",
            "customer_name": t.customer_name or "Walk-in Guest",
            "pickup_status": req.status if req else ("delivered" if ho else "none"),
            "pickup_requested_at": req.requested_at.isoformat() if (req and req.requested_at) else None,
            "otp_verification_status": latest_otp.status if latest_otp else "none",
            "failed_attempts": int(failed_for_ticket),
            "valet_employee_name": emp_name,
            "handover_status": ho.handover_status if ho else ("pending_verification" if req else "parked"),
            "handover_timestamp": ho.handover_time.isoformat() if (ho and ho.handover_time) else None,
        })

    return {
        "summary": {
            "pending_pickup_requests": pending_pickups,
            "verified_ready_handovers": verified_ready_cnt,
            "completed_handovers": completed_cnt,
            "failed_otp_attempts": int(total_failed_attempts),
        },
        "items": items,
    }
