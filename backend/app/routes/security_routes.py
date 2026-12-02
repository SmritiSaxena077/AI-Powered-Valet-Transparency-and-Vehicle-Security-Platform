from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import SecurityAlert, SecuritySetting, ValetTicket, Vehicle
from app.schemas.schemas import AlertResolveRequest, SecurityThresholdUpdate
from app.core.security import require_roles
from app.core.config import settings
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/security", tags=["Security & Incident Response"])


def _get_or_init_thresholds(db: Session) -> SecuritySetting:
    cfg = db.query(SecuritySetting).first()
    if not cfg:
        cfg = SecuritySetting(
            geofence_center_lat=settings.GEOFENCE_CENTER_LAT,
            geofence_center_lng=settings.GEOFENCE_CENTER_LNG,
            geofence_radius_meters=settings.GEOFENCE_RADIUS_METERS,
            speed_limit_kmh=settings.SPEED_LIMIT_KMH,
            parked_drift_threshold_meters=settings.PARKED_DRIFT_THRESHOLD_METERS,
            max_excursion_meters=settings.MAX_EXCURSION_METERS,
            gps_disconnect_timeout_seconds=settings.GPS_DISCONNECT_TIMEOUT_SECONDS,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _serialize_alert(a: SecurityAlert, db: Session) -> dict:
    plate = None
    ticket_uuid = None
    if a.ticket_id:
        t = db.query(ValetTicket).filter(ValetTicket.id == a.ticket_id).first()
        if t:
            ticket_uuid = t.ticket_uuid
            if t.vehicle:
                plate = t.vehicle.license_plate
    if not plate and a.vehicle_id:
        v = db.query(Vehicle).filter(Vehicle.id == a.vehicle_id).first()
        if v:
            plate = v.license_plate

    norm_status = a.status
    if norm_status == "active":
        norm_status = "critical" if a.severity == "critical" else "warning"

    return {
        "id": a.id,
        "ticket_id": a.ticket_id,
        "ticket_uuid": ticket_uuid,
        "vehicle_id": a.vehicle_id,
        "license_plate": plate or "—",
        "alert_type": a.alert_type,
        "severity": a.severity,
        "status": norm_status,
        "title": a.title,
        "description": a.description,
        "last_latitude": a.last_latitude,
        "last_longitude": a.last_longitude,
        "speed_kmh": a.speed_kmh,
        "distance_travelled_meters": a.distance_travelled_meters,
        "resolved_by": a.resolved_by,
        "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("/alerts")
def get_security_alerts(
    status_filter: Optional[str] = None,
    severity_filter: Optional[str] = None,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: retrieve enriched security & joyriding alerts."""
    query = db.query(SecurityAlert)
    if status_filter:
        query = query.filter(SecurityAlert.status == status_filter)
    if severity_filter:
        query = query.filter(SecurityAlert.severity == severity_filter)

    alerts = query.order_by(SecurityAlert.created_at.desc()).limit(200).all()
    return [_serialize_alert(a, db) for a in alerts]


@router.put("/alerts/{alert_id}/resolve")
def resolve_security_alert(
    alert_id: int,
    payload: AlertResolveRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: marks an active security incident as resolved with audit trail."""
    alert = db.query(SecurityAlert).filter(SecurityAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Security alert not found.")

    alert.status = "resolved"
    alert.resolved_by = current_user.get("full_name", "Management Head")
    alert.resolved_at = datetime.now(timezone.utc)
    if payload.resolution_notes:
        alert.description = f"{alert.description} [Resolution: {payload.resolution_notes}]"

    db.commit()
    db.refresh(alert)

    NotificationService.log_activity(
        db,
        action="SECURITY_ALERT_RESOLVED",
        user_id=int(current_user["sub"]),
        entity_type="security_alert",
        entity_id=alert.id,
        details=f"Resolved alert #{alert.id}: {alert.title}",
    )
    return _serialize_alert(alert, db)


@router.get("/summary")
def get_security_summary(
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Summary counts of incidents grouped by severity and active status."""
    unresolved_q = db.query(SecurityAlert).filter(SecurityAlert.status != "resolved")
    active_count = unresolved_q.count()
    critical_count = unresolved_q.filter(SecurityAlert.severity == "critical").count()
    warning_count = max(0, active_count - critical_count)
    resolved_count = db.query(SecurityAlert).filter(SecurityAlert.status == "resolved").count()

    return {
        "active_alerts": active_count,
        "critical_alerts": critical_count,
        "warning_alerts": warning_count,
        "resolved_alerts": resolved_count,
        "incident_threat_level": "CRITICAL" if critical_count > 0 else ("WARNING" if active_count > 0 else "NORMAL"),
    }


@router.get("/thresholds")
def get_security_thresholds(
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: fetch configurable joyride & geofence thresholds."""
    cfg = _get_or_init_thresholds(db)
    return {
        "geofence_center_lat": cfg.geofence_center_lat,
        "geofence_center_lng": cfg.geofence_center_lng,
        "geofence_radius_meters": cfg.geofence_radius_meters,
        "speed_limit_kmh": cfg.speed_limit_kmh,
        "parked_drift_threshold_meters": cfg.parked_drift_threshold_meters,
        "max_excursion_meters": cfg.max_excursion_meters,
        "gps_disconnect_timeout_seconds": cfg.gps_disconnect_timeout_seconds,
    }


@router.put("/thresholds")
def update_security_thresholds(
    payload: SecurityThresholdUpdate,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Management-only: update geofence, speed, parked drift, and disconnect thresholds."""
    cfg = _get_or_init_thresholds(db)
    for field in (
        "geofence_center_lat",
        "geofence_center_lng",
        "geofence_radius_meters",
        "speed_limit_kmh",
        "parked_drift_threshold_meters",
        "max_excursion_meters",
        "gps_disconnect_timeout_seconds",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(cfg, field, val)
    db.commit()
    db.refresh(cfg)

    NotificationService.log_activity(
        db,
        action="SECURITY_THRESHOLDS_UPDATED",
        user_id=int(current_user["sub"]),
        entity_type="security_settings",
        entity_id=cfg.id,
        details=f"Updated security thresholds (radius={cfg.geofence_radius_meters}m, speed={cfg.speed_limit_kmh}km/h).",
    )
    return {
        "message": "Security thresholds updated.",
        "geofence_center_lat": cfg.geofence_center_lat,
        "geofence_center_lng": cfg.geofence_center_lng,
        "geofence_radius_meters": cfg.geofence_radius_meters,
        "speed_limit_kmh": cfg.speed_limit_kmh,
        "parked_drift_threshold_meters": cfg.parked_drift_threshold_meters,
        "max_excursion_meters": cfg.max_excursion_meters,
        "gps_disconnect_timeout_seconds": cfg.gps_disconnect_timeout_seconds,
    }
