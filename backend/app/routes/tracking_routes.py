from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import GpsTracking, ValetTicket, Vehicle
from app.schemas.schemas import GpsLogCreate, GpsLogOut, JoyrideAssessmentOut
from app.core.security import require_roles
from app.ai_models.joyride_detection.geofencing import GeofenceManager
from app.ai_models.joyride_detection.joyride_detection import JoyrideAnomalyDetector
from app.ai_models.joyride_detection.gps_tracking import GpsSimulator
from app.services.notification_service import NotificationService
from app.core.config import settings

router = APIRouter(prefix="/api/tracking", tags=["GPS & Joyride Tracking"])

geofence_mgr = GeofenceManager(
    center_lat=settings.GEOFENCE_CENTER_LAT,
    center_lng=settings.GEOFENCE_CENTER_LNG,
    radius_meters=settings.GEOFENCE_RADIUS_METERS
)
joyride_detector = JoyrideAnomalyDetector(geofence_manager=geofence_mgr)
simulator = GpsSimulator(center_lat=settings.GEOFENCE_CENTER_LAT, center_lng=settings.GEOFENCE_CENTER_LNG)

@router.get("/geofence")
def get_geofence_configuration():
    """Returns facility geofence center, radius, and perimeter polygon for map rendering."""
    return geofence_mgr.get_geofence_details()

@router.post("/log", response_model=GpsLogOut)
def record_gps_telemetry(
    payload: GpsLogCreate,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Submits a vehicle GPS coordinate event.
    Evaluates in real-time for perimeter breaches, overspeeding, and joyriding.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == payload.ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    # Fetch last known speed for acceleration analysis
    last_log = db.query(GpsTracking).filter(
        GpsTracking.ticket_id == payload.ticket_id
    ).order_by(GpsTracking.recorded_at.desc()).first()
    prev_speed = last_log.speed_kmh if last_log else 0.0

    eval_result = joyride_detector.evaluate_telemetry(
        lat=payload.latitude,
        lng=payload.longitude,
        speed_kmh=payload.speed_kmh or 0.0,
        prev_speed_kmh=prev_speed,
        time_delta_seconds=2.0,
        vehicle_plate=ticket.vehicle.license_plate
    )

    is_inside = not eval_result["geofence_breach"]

    # Store GPS coordinate
    gps_record = GpsTracking(
        ticket_id=ticket.id,
        vehicle_id=ticket.vehicle_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        speed_kmh=payload.speed_kmh or 0.0,
        heading=payload.heading or 0.0,
        is_in_geofence=is_inside,
        is_simulated=payload.is_simulated if payload.is_simulated is not None else True,
        recorded_at=datetime.now(timezone.utc)
    )
    db.add(gps_record)

    # Dispatch alerts if anomalies were triggered
    for alert_data in eval_result["generated_alerts"]:
        NotificationService.dispatch_security_alert(
            db,
            ticket_id=ticket.id,
            vehicle_id=ticket.vehicle_id,
            alert_type=alert_data["alert_type"],
            severity=alert_data["severity"],
            title=alert_data["title"],
            description=alert_data["description"]
        )

    db.commit()
    db.refresh(gps_record)
    return gps_record

@router.get("/ticket/{ticket_id}", response_model=List[GpsLogOut])
def get_ticket_gps_history(
    ticket_id: int,
    limit: int = Query(50, ge=1, le=200),
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Fetches GPS trail history for interactive Leaflet map rendering."""
    return db.query(GpsTracking).filter(
        GpsTracking.ticket_id == ticket_id
    ).order_by(GpsTracking.recorded_at.desc()).limit(limit).all()

@router.post("/simulate/{ticket_id}")
def simulate_vehicle_movement(
    ticket_id: int,
    scenario: str = Query("normal", pattern="^(normal|joyride)$"),
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Executes a high-fidelity GPS trajectory simulation.
    - 'normal': Safe parking trajectory inside facility.
    - 'joyride': Unauthorized excursion breaching geofence with speed spikes.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    simulated_route = simulator.generate_route(scenario=scenario)
    saved_breadcrumbs = []

    for pt in simulated_route:
        assessment = pt["risk_assessment"]
        log_entry = GpsTracking(
            ticket_id=ticket.id,
            vehicle_id=ticket.vehicle_id,
            latitude=pt["latitude"],
            longitude=pt["longitude"],
            speed_kmh=pt["speed_kmh"],
            heading=pt["heading"],
            is_in_geofence=pt["is_in_geofence"],
            is_simulated=True,
            recorded_at=datetime.now(timezone.utc)
        )
        db.add(log_entry)
        saved_breadcrumbs.append(log_entry)

        # Dispatch any generated security alerts
        for al in assessment["generated_alerts"]:
            NotificationService.dispatch_security_alert(
                db,
                ticket_id=ticket.id,
                vehicle_id=ticket.vehicle_id,
                alert_type=al["alert_type"],
                severity=al["severity"],
                title=al["title"],
                description=al["description"]
            )

    db.commit()

    return {
        "message": f"Successfully executed '{scenario}' GPS simulation.",
        "ticket_id": ticket_id,
        "scenario": scenario,
        "is_simulated": True,
        "points_generated": len(simulated_route),
        "geofence_status": "BREACHED" if scenario == "joyride" else "SECURE_INSIDE",
        "route_waypoints": simulated_route
    }


# In-memory pool of dedicated Android GPS phones (per README Section 9)
_GPS_DEVICE_POOL = [
    {"device_id": "GPS-DEVICE-01", "device_name": "Pixel-Tracker-01", "status": "available", "assigned_ticket_id": None, "last_seen_at": None},
    {"device_id": "GPS-DEVICE-02", "device_name": "Pixel-Tracker-02", "status": "available", "assigned_ticket_id": None, "last_seen_at": None},
    {"device_id": "GPS-DEVICE-03", "device_name": "Galaxy-Tracker-03", "status": "available", "assigned_ticket_id": None, "last_seen_at": None},
    {"device_id": "GPS-DEVICE-04", "device_name": "Galaxy-Tracker-04", "status": "available", "assigned_ticket_id": None, "last_seen_at": None},
    {"device_id": "GPS-DEVICE-05", "device_name": "OnePlus-Tracker-05", "status": "available", "assigned_ticket_id": None, "last_seen_at": None},
]


@router.get("/devices")
def list_gps_devices(
    current_user: dict = Depends(require_roles(["valet_staff", "admin"]))
):
    """List dedicated Android GPS tracking devices and their current assignment status."""
    return _GPS_DEVICE_POOL


@router.post("/devices/assign")
def assign_gps_device(
    payload: dict,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Assign or release a dedicated GPS tracking phone to/from an active ticket."""
    device_id = payload.get("device_id")
    ticket_id = payload.get("ticket_id")
    release = bool(payload.get("release", False))

    device = next((d for d in _GPS_DEVICE_POOL if d["device_id"] == device_id), None)
    if not device:
        raise HTTPException(status_code=404, detail="GPS device not found.")

    if release:
        device["status"] = "available"
        device["assigned_ticket_id"] = None
        return {"message": f"Released {device_id} back to available pool.", "device": device}

    if device["status"] == "assigned" and device["assigned_ticket_id"] != ticket_id:
        raise HTTPException(status_code=400, detail=f"{device_id} is already assigned to ticket #{device['assigned_ticket_id']}.")

    if not ticket_id:
        raise HTTPException(status_code=400, detail="ticket_id is required when assigning a GPS device.")

    ticket = db.query(ValetTicket).filter(ValetTicket.id == int(ticket_id)).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Valet ticket not found.")

    device["status"] = "assigned"
    device["assigned_ticket_id"] = ticket.id
    device["last_seen_at"] = datetime.now(timezone.utc).isoformat()
    return {"message": f"Assigned {device_id} to {ticket.ticket_uuid}.", "device": device}


@router.get("/ticket/{ticket_id}/latest")
def get_latest_phone_location(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Returns latest phone-reported location, last update timestamp, and tracking health."""
    latest = (
        db.query(GpsTracking)
        .filter(GpsTracking.ticket_id == ticket_id)
        .order_by(GpsTracking.recorded_at.desc())
        .first()
    )
    assigned_dev = next((d for d in _GPS_DEVICE_POOL if d["assigned_ticket_id"] == ticket_id), None)

    if not latest:
        return {
            "ticket_id": ticket_id,
            "location_source": "phone_reported",
            "tracking_health": "awaiting_signal" if assigned_dev else "inactive",
            "device_id": assigned_dev["device_id"] if assigned_dev else None,
            "latest": None,
        }

    return {
        "ticket_id": ticket_id,
        "location_source": "phone_reported",
        "tracking_health": "healthy" if latest.is_in_geofence else "geofence_alert",
        "device_id": assigned_dev["device_id"] if assigned_dev else "GPS-DEVICE-SIM",
        "latest": {
            "latitude": latest.latitude,
            "longitude": latest.longitude,
            "speed_kmh": latest.speed_kmh,
            "heading": latest.heading,
            "is_in_geofence": latest.is_in_geofence,
            "is_simulated": latest.is_simulated,
            "recorded_at": latest.recorded_at.isoformat() if latest.recorded_at else None,
        },
    }
