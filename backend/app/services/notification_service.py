import json
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.models import ActivityLog, SecurityAlert, ValetTicket, User

class NotificationService:
    """
    Centralized event dispatcher and notification manager.
    Coordinates security alerts, in-app customer status updates, and audit logging.
    """

    @staticmethod
    def log_activity(
        db: Session,
        action: str,
        user_id: Optional[int] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[int] = None,
        details: Optional[str] = None,
        ip_address: Optional[str] = None
    ) -> ActivityLog:
        """Records an audit trail entry."""
        log = ActivityLog(
            user_id=user_id,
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
        """Creates and logs an urgent security alert."""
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

        # Also create corresponding activity log
        log = ActivityLog(
            action=f"SECURITY_ALERT_{alert_type.upper()}",
            entity_type="security_alert",
            details=f"[{severity.upper()}] {title}: {description}",
            created_at=datetime.now(timezone.utc)
        )
        db.add(log)
        db.commit()
        db.refresh(alert)
        return alert

    @staticmethod
    def get_user_notifications(db: Session, user_id: int) -> List[Dict[str, Any]]:
        """
        Synthesizes recent in-app notifications for a user based on their tickets and active alerts.
        """
        # Fetch user tickets
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return []

        notifications = []

        if user.role == "customer":
            tickets = db.query(ValetTicket).filter(ValetTicket.customer_id == user_id).all()
            for t in tickets:
                if t.status == "checked_in":
                    notifications.append({
                        "id": f"notif-checkin-{t.id}",
                        "title": "Vehicle Checked In",
                        "message": f"Your vehicle {t.vehicle.make} {t.vehicle.model} ({t.vehicle.license_plate}) has been received at the portico.",
                        "type": "info",
                        "timestamp": t.check_in_time.isoformat() if t.check_in_time else t.created_at.isoformat()
                    })
                elif t.status == "parked":
                    notifications.append({
                        "id": f"notif-parked-{t.id}",
                        "title": "Vehicle Parked Securely",
                        "message": f"Assigned to Slot {t.parking_slot.slot_number if t.parking_slot else 'VIP-01'}. Geofence and joyride monitoring active.",
                        "type": "success",
                        "timestamp": t.parked_time.isoformat() if t.parked_time else t.created_at.isoformat()
                    })
                elif t.status == "ready_for_pickup":
                    notifications.append({
                        "id": f"notif-ready-{t.id}",
                        "title": "Vehicle Ready for Pickup!",
                        "message": f"Your vehicle is parked at the valet exit portico. Please show your QR ticket to the attendant.",
                        "type": "success",
                        "timestamp": t.retrieval_requested_time.isoformat() if t.retrieval_requested_time else t.created_at.isoformat()
                    })

                # Active security alerts for customer
                for alert in t.security_alerts:
                    notifications.append({
                        "id": f"notif-alert-{alert.id}",
                        "title": f"Security Alert: {alert.title}",
                        "message": alert.description,
                        "type": "danger",
                        "timestamp": alert.created_at.isoformat()
                    })
        else:
            # Staff / Admin see recent system logs and alerts
            recent_alerts = db.query(SecurityAlert).order_by(SecurityAlert.created_at.desc()).limit(15).all()
            for alert in recent_alerts:
                notifications.append({
                    "id": f"staff-alert-{alert.id}",
                    "title": alert.title,
                    "message": alert.description,
                    "type": "danger" if alert.severity in ["critical", "high"] else "warning",
                    "status": alert.status,
                    "timestamp": alert.created_at.isoformat()
                })

        return sorted(notifications, key=lambda x: x["timestamp"], reverse=True)
