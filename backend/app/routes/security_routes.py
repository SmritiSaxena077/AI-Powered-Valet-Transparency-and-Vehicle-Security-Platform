from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import SecurityAlert
from app.schemas.schemas import AlertOut, AlertResolveRequest
from app.core.security import require_roles

router = APIRouter(prefix="/api/security", tags=["Security & Incident Response"])

@router.get("/alerts", response_model=List[AlertOut])
def get_security_alerts(
    status_filter: Optional[str] = None,
    severity_filter: Optional[str] = None,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve security alerts. Filterable by status (active/resolved) and severity."""
    query = db.query(SecurityAlert)
    if status_filter:
        query = query.filter(SecurityAlert.status == status_filter)
    if severity_filter:
        query = query.filter(SecurityAlert.severity == severity_filter)

    return query.order_by(SecurityAlert.created_at.desc()).all()

@router.put("/alerts/{alert_id}/resolve", response_model=AlertOut)
def resolve_security_alert(
    alert_id: int,
    payload: AlertResolveRequest,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Marks an active security incident as resolved with staff audit trail."""
    alert = db.query(SecurityAlert).filter(SecurityAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Security alert not found.")

    alert.status = "resolved"
    alert.resolved_by = current_user.get("full_name", "Authorized Officer")
    alert.resolved_at = datetime.now(timezone.utc)
    if payload.resolution_notes:
        alert.description += f" [Resolution: {payload.resolution_notes}]"

    db.commit()
    db.refresh(alert)
    return alert

@router.get("/summary")
def get_security_summary(db: Session = Depends(get_db)):
    """Summary counts of incidents grouped by severity and active status."""
    active_count = db.query(SecurityAlert).filter(SecurityAlert.status == "active").count()
    critical_count = db.query(SecurityAlert).filter(
        SecurityAlert.status == "active",
        SecurityAlert.severity == "critical"
    ).count()
    resolved_count = db.query(SecurityAlert).filter(SecurityAlert.status == "resolved").count()

    return {
        "active_alerts": active_count,
        "critical_alerts": critical_count,
        "resolved_alerts": resolved_count,
        "incident_threat_level": "CRITICAL" if critical_count > 0 else ("ELEVATED" if active_count > 0 else "NOMINAL")
    }
