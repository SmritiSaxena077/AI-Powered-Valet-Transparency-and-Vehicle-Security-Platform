from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import (
    GpsTracking, ValetTicket, GpsDevice, SecuritySetting, SecurityAlert
)
from app.schemas.schemas import GpsLogCreate, GpsLogOut
from app.core.security import require_roles
from app.ai_models.joyride_detection.geofencing import GeofenceManager
from app.ai_models.joyride_detection.joyride_detection import JoyrideAnomalyDetector
from app.services.notification_service import NotificationService
from app.core.config import settings

router = APIRouter(prefix="/api/tracking", tags=["GPS & Joyride Tracking"])


def _load_security_config(db: Session) -> SecuritySetting:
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


def _dispatch_enriched_alert(
    db: Session,
    ticket: ValetTicket,
    alert_type: str,
    severity: str,
    title: str,
    description: str,
    lat: Optional[float],
    lng: Optional[float],
    speed_kmh: Optional[float],
    distance_m: Optional[float],
):
    alert = SecurityAlert(
        ticket_id=ticket.id,
        vehicle_id=ticket.vehicle_id,
        alert_type=alert_type,
        severity=severity,
        status="critical" if severity == "critical" else "warning",
        title=title,
        description=description,
        last_latitude=lat,
        last_longitude=lng,
        speed_kmh=speed_kmh,
        distance_travelled_meters=distance_m,
        created_at=datetime.now(timezone.utc),
    )
    db.add(alert)
    NotificationService.log_activity(
        db,
        action=f"SECURITY_ALERT_{alert_type.upper()}",
        entity_type="security_alert",
        details=f"[{severity.upper()}] {title}: {description}",
    )


@router.get("/geofence")
def get_geofence_configuration(
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Returns facility geofence center, radius, and perimeter polygon for map rendering."""
    cfg = _load_security_config(db)
    mgr = GeofenceManager(
        center_lat=cfg.geofence_center_lat,
        center_lng=cfg.geofence_center_lng,
        radius_meters=cfg.geofence_radius_meters,
    )
    return mgr.get_geofence_details()


@router.post("/log", response_model=GpsLogOut)
def record_gps_telemetry(
    payload: GpsLogCreate,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Records verified device GPS telemetry for an active valet ticket.
    Validates ticket_id & vehicle_id consistency, filters GPS accuracy drift,
    and triggers joyride/unexpected-movement alerts against configurable thresholds.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == payload.ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if ticket.status == "completed":
        raise HTTPException(status_code=400, detail="Cannot log GPS telemetry for a completed ticket.")
    if payload.vehicle_id != ticket.vehicle_id:
        raise HTTPException(
            status_code=400,
            detail=f"vehicle_id mismatch: ticket #{ticket.id} is bound to vehicle_id={ticket.vehicle_id}, got {payload.vehicle_id}.",
        )

    cfg = _load_security_config(db)
    geofence_mgr = GeofenceManager(
        center_lat=cfg.geofence_center_lat,
        center_lng=cfg.geofence_center_lng,
        radius_meters=cfg.geofence_radius_meters,
    )
    detector = JoyrideAnomalyDetector(
        geofence_manager=geofence_mgr,
        speed_limit_kmh=cfg.speed_limit_kmh,
    )

    now = datetime.now(timezone.utc)
    plate = ticket.vehicle.license_plate if ticket.vehicle else ticket.ticket_uuid

    last_log = (
        db.query(GpsTracking)
        .filter(GpsTracking.ticket_id == ticket.id, GpsTracking.is_simulated == False)
        .order_by(GpsTracking.recorded_at.desc())
        .first()
    )

    # Calculate movement delta and cumulative real distance
    distance_delta = 0.0
    time_delta = 3.0
    prev_speed = 0.0
    if last_log:
        distance_delta = geofence_mgr.haversine_distance(
            last_log.latitude, last_log.longitude, payload.latitude, payload.longitude
        )
        prev_t = last_log.recorded_at
        if prev_t:
            if prev_t.tzinfo is None:
                prev_t = prev_t.replace(tzinfo=timezone.utc)
            time_delta = max(1.0, (now - prev_t).total_seconds())
        prev_speed = last_log.speed_kmh or 0.0

    # Cumulative custody travel distance
    all_real_logs = (
        db.query(GpsTracking)
        .filter(GpsTracking.ticket_id == ticket.id, GpsTracking.is_simulated == False)
        .order_by(GpsTracking.recorded_at.asc())
        .all()
    )
    cumulative_distance = sum(float(l.distance_delta_meters or 0.0) for l in all_real_logs) + distance_delta

    # Filter GPS jitter based on reported accuracy
    accuracy = float(payload.accuracy_meters) if payload.accuracy_meters is not None else 10.0
    low_accuracy = accuracy > settings.GPS_MAX_ACCEPTABLE_ACCURACY_METERS
    drift_guard = max(cfg.parked_drift_threshold_meters, accuracy * 1.5)
    effective_speed = float(payload.speed_kmh or 0.0)
    is_genuine_movement = (not low_accuracy) and (distance_delta > drift_guard or effective_speed > 8.0)

    is_inside, dist_from_hub = geofence_mgr.is_within_geofence(payload.latitude, payload.longitude)

    gps_record = GpsTracking(
        ticket_id=ticket.id,
        vehicle_id=ticket.vehicle_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        speed_kmh=effective_speed,
        heading=float(payload.heading or 0.0),
        accuracy_meters=accuracy,
        distance_from_hub_meters=round(dist_from_hub, 1),
        distance_delta_meters=round(distance_delta, 1) if not low_accuracy else 0.0,
        is_moving=is_genuine_movement,
        is_in_geofence=is_inside,
        is_simulated=bool(payload.is_simulated),
        source=payload.source or "android_gps",
        recorded_at=now,
    )
    db.add(gps_record)

    # Update assigned GPS tracker device heartbeat if linked
    dev = db.query(GpsDevice).filter(GpsDevice.assigned_ticket_id == ticket.id).first()
    if dev:
        dev.last_seen_at = now
        dev.last_latitude = payload.latitude
        dev.last_longitude = payload.longitude

    # Only run security alerts on non-simulated coordinates & suppress jitter when accuracy is poor
    if not payload.is_simulated and not low_accuracy:
        eval_result = detector.evaluate_telemetry(
            lat=payload.latitude,
            lng=payload.longitude,
            speed_kmh=effective_speed,
            prev_speed_kmh=prev_speed,
            time_delta_seconds=time_delta,
            vehicle_plate=plate,
        )
        for alert_data in eval_result["generated_alerts"]:
            sev = "critical" if alert_data["severity"] == "critical" else "warning"
            _dispatch_enriched_alert(
                db, ticket,
                alert_type=alert_data["alert_type"],
                severity=sev,
                title=alert_data["title"],
                description=alert_data["description"],
                lat=payload.latitude,
                lng=payload.longitude,
                speed_kmh=effective_speed,
                distance_m=round(cumulative_distance, 1),
            )

        # Unexpected movement while status == 'parked'
        if ticket.status == "parked" and is_genuine_movement and distance_delta > drift_guard:
            _dispatch_enriched_alert(
                db, ticket,
                alert_type="unexpected_movement",
                severity="critical" if distance_delta > (drift_guard * 2.5) else "warning",
                title=f"UNEXPECTED MOVEMENT: {plate} Moved While Parked",
                description=(
                    f"Vehicle {plate} ({ticket.ticket_uuid}) moved {round(distance_delta, 1)}m "
                    f"while assigned parked status without a pickup retrieval request."
                ),
                lat=payload.latitude,
                lng=payload.longitude,
                speed_kmh=effective_speed,
                distance_m=round(cumulative_distance, 1),
            )

        # Excessive cumulative excursion distance
        if cumulative_distance > cfg.max_excursion_meters:
            existing_exc = (
                db.query(SecurityAlert)
                .filter(
                    SecurityAlert.ticket_id == ticket.id,
                    SecurityAlert.alert_type == "excessive_distance",
                    SecurityAlert.status != "resolved",
                )
                .first()
            )
            if not existing_exc:
                _dispatch_enriched_alert(
                    db, ticket,
                    alert_type="excessive_distance",
                    severity="warning",
                    title=f"EXCESSIVE DISTANCE: {plate}",
                    description=(
                        f"Cumulative vehicle movement ({round(cumulative_distance, 1)}m) "
                        f"exceeded permitted threshold ({cfg.max_excursion_meters}m)."
                    ),
                    lat=payload.latitude,
                    lng=payload.longitude,
                    speed_kmh=effective_speed,
                    distance_m=round(cumulative_distance, 1),
                )

    db.commit()
    db.refresh(gps_record)
    return gps_record


@router.get("/ticket/{ticket_id}", response_model=List[GpsLogOut])
def get_ticket_gps_history(
    ticket_id: int,
    limit: int = Query(50, ge=1, le=200),
    include_simulated: bool = Query(False),
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Fetches real GPS trail history for interactive map rendering."""
    q = db.query(GpsTracking).filter(GpsTracking.ticket_id == ticket_id)
    if not include_simulated:
        q = q.filter(GpsTracking.is_simulated == False)
    return q.order_by(GpsTracking.recorded_at.desc()).limit(limit).all()


@router.get("/devices")
def list_gps_devices(
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """List dedicated GPS tracker devices persisted in Supabase and check disconnect timeouts."""
    cfg = _load_security_config(db)
    now = datetime.now(timezone.utc)
    devices = db.query(GpsDevice).order_by(GpsDevice.device_id.asc()).all()
    out = []
    for d in devices:
        disconnected = False
        if d.status == "assigned" and d.last_seen_at:
            ls = d.last_seen_at.replace(tzinfo=timezone.utc) if d.last_seen_at.tzinfo is None else d.last_seen_at
            elapsed = (now - ls).total_seconds()
            if elapsed > cfg.gps_disconnect_timeout_seconds:
                disconnected = True
                t = db.query(ValetTicket).filter(ValetTicket.id == d.assigned_ticket_id).first()
                if t and t.status != "completed":
                    existing = (
                        db.query(SecurityAlert)
                        .filter(
                            SecurityAlert.ticket_id == t.id,
                            SecurityAlert.alert_type == "gps_disconnected",
                            SecurityAlert.status != "resolved",
                        )
                        .first()
                    )
                    if not existing:
                        plate = t.vehicle.license_plate if t.vehicle else t.ticket_uuid
                        _dispatch_enriched_alert(
                            db, t,
                            alert_type="gps_disconnected",
                            severity="warning",
                            title=f"GPS TRACKER DISCONNECTED: {plate}",
                            description=f"Tracker {d.device_id} stopped sending pings for {int(elapsed)}s (> {cfg.gps_disconnect_timeout_seconds}s threshold).",
                            lat=d.last_latitude,
                            lng=d.last_longitude,
                            speed_kmh=0.0,
                            distance_m=0.0,
                        )
                        db.commit()
        out.append({
            "id": d.id,
            "device_id": d.device_id,
            "device_name": d.device_name,
            "status": d.status,
            "assigned_ticket_id": d.assigned_ticket_id,
            "assigned_vehicle_id": d.assigned_vehicle_id,
            "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
            "connection_status": "disconnected" if disconnected else ("online" if d.status == "assigned" else "standby"),
        })
    return out


@router.post("/devices/assign")
def assign_gps_device(
    payload: dict,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Assign or release a persistent GPS tracking phone to/from an active ticket & vehicle."""
    device_id = payload.get("device_id")
    ticket_id = payload.get("ticket_id")
    release = bool(payload.get("release", False))

    device = db.query(GpsDevice).filter(GpsDevice.device_id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="GPS device not found.")

    if release:
        device.status = "available"
        device.assigned_ticket_id = None
        device.assigned_vehicle_id = None
        db.commit()
        return {"message": f"Released {device_id} back to available pool.", "device_id": device.device_id, "status": "available"}

    if device.status == "assigned" and device.assigned_ticket_id != ticket_id:
        raise HTTPException(status_code=400, detail=f"{device_id} is already assigned to ticket #{device.assigned_ticket_id}.")

    if not ticket_id:
        raise HTTPException(status_code=400, detail="ticket_id is required when assigning a GPS device.")

    ticket = db.query(ValetTicket).filter(ValetTicket.id == int(ticket_id)).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Valet ticket not found.")
    if ticket.status == "completed":
        raise HTTPException(status_code=400, detail="Cannot bind GPS device to a completed ticket.")

    device.status = "assigned"
    device.assigned_ticket_id = ticket.id
    device.assigned_vehicle_id = ticket.vehicle_id
    device.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "message": f"Assigned {device_id} to {ticket.ticket_uuid}.",
        "device_id": device.device_id,
        "ticket_id": ticket.id,
        "vehicle_id": ticket.vehicle_id,
    }


@router.get("/ticket/{ticket_id}/latest")
def get_latest_phone_location(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Returns latest real phone-reported GPS location, accuracy, and tracking health."""
    latest = (
        db.query(GpsTracking)
        .filter(GpsTracking.ticket_id == ticket_id, GpsTracking.is_simulated == False)
        .order_by(GpsTracking.recorded_at.desc())
        .first()
    )
    assigned_dev = db.query(GpsDevice).filter(GpsDevice.assigned_ticket_id == ticket_id).first()

    if not latest:
        return {
            "ticket_id": ticket_id,
            "location_source": "android_gps",
            "tracking_health": "awaiting_signal" if assigned_dev else "inactive",
            "device_id": assigned_dev.device_id if assigned_dev else None,
            "latest": None,
        }

    return {
        "ticket_id": ticket_id,
        "vehicle_id": latest.vehicle_id,
        "location_source": latest.source or "android_gps",
        "tracking_health": "healthy" if latest.is_in_geofence else "geofence_alert",
        "device_id": assigned_dev.device_id if assigned_dev else "ACTIVE-GPS-BEACON",
        "latest": {
            "latitude": latest.latitude,
            "longitude": latest.longitude,
            "speed_kmh": latest.speed_kmh,
            "heading": latest.heading,
            "accuracy_meters": latest.accuracy_meters,
            "distance_from_hub_meters": latest.distance_from_hub_meters,
            "is_in_geofence": latest.is_in_geofence,
            "is_simulated": latest.is_simulated,
            "recorded_at": latest.recorded_at.isoformat() if latest.recorded_at else None,
        },
    }
