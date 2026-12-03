from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.models import ActivityLog, SecurityAlert, RetrievalRequest, ValetTicket, User


class NotificationService:
    """
    Centralized event dispatcher and notification manager.
    Coordinates incoming pickup requests, security alerts, and audit logging.
    """

    @staticmethod
    def log_activity(
        db: Session,
        action: str,
        user_id: Optional[int] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[int] = None,
        details: Optional[str] = None,
        ip_address: Optional[str] = None,
        employee_id: Optional[int] = None,
        activity_type: Optional[str] = None,
    ) -> ActivityLog:
        resolved_emp_id = employee_id
        if resolved_emp_id is None and user_id is not None:
            from app.models.models import ValetStaff
            sp = db.query(ValetStaff).filter(ValetStaff.user_id == user_id).first()
            if sp:
                resolved_emp_id = sp.id

        log = ActivityLog(
            user_id=user_id,
            employee_id=resolved_emp_id,
            activity_type=activity_type or action,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
            ip_address=ip_address,
            created_at=datetime.now(timezone.utc)
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log

    @staticmethod
    def dispatch_security_alert(
        db: Session,
        ticket_id: Optional[int],
        vehicle_id: Optional[int],
        alert_type: str,
        severity: str,
        title: str,
        description: str
    ) -> SecurityAlert:
        alert = SecurityAlert(
            ticket_id=ticket_id,
            vehicle_id=vehicle_id,
            alert_type=alert_type,
            severity=severity,
            title=title,
            description=description,
            status="active",
            created_at=datetime.now(timezone.utc)
        )
        db.add(alert)
        db.add(ActivityLog(
            action=f"SECURITY_ALERT_{alert_type.upper()}",
            entity_type="security_alert",
            details=f"[{severity.upper()}] {title}: {description}",
            created_at=datetime.now(timezone.utc)
        ))
        db.commit()
        db.refresh(alert)
        return alert

    @staticmethod
    def get_user_notifications(db: Session, user_id: int) -> List[Dict[str, Any]]:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return []

        notifications: List[Dict[str, Any]] = []

        # Incoming & active pickup requests for staff and management
        if user.role in ("valet_staff", "admin", "super_admin"):
            pending_reqs = (
                db.query(RetrievalRequest)
                .filter(RetrievalRequest.status.in_(["queued", "locating", "assigned", "preparing", "fetching", "on_the_way", "ready"]))
                .order_by(RetrievalRequest.requested_at.desc())
                .limit(20)
                .all()
            )
            for req in pending_reqs:
                t = req.ticket
                plate = t.vehicle.license_plate if t and t.vehicle else f"Ticket #{req.ticket_id}"
                slot = t.parking_slot.slot_number if t and t.parking_slot else "Unassigned"
                notifications.append({
                    "id": f"pickup-{req.id}",
                    "title": f"Pickup Request: {plate}",
                    "message": f"Slot {slot} • Status: {req.status.upper()} • Ticket {t.ticket_uuid if t else ''}",
                    "type": "pickup" if req.status == "queued" else "info",
                    "status": req.status,
                    "ticket_id": req.ticket_id,
                    "timestamp": req.requested_at.isoformat() if req.requested_at else datetime.now(timezone.utc).isoformat()
                })

            recent_alerts = db.query(SecurityAlert).order_by(SecurityAlert.created_at.desc()).limit(10).all()
            for alert in recent_alerts:
                notifications.append({
                    "id": f"staff-alert-{alert.id}",
                    "title": alert.title,
                    "message": alert.description,
                    "type": "danger" if alert.severity in ["critical", "high"] else "warning",
                    "status": alert.status,
                    "ticket_id": alert.ticket_id,
                    "timestamp": alert.created_at.isoformat()
                })

        return sorted(notifications, key=lambda x: x["timestamp"], reverse=True)
