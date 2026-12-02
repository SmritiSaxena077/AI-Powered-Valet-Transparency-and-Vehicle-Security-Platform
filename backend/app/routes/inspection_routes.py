import os
import shutil
import json
from pathlib import Path
from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import ValetTicket, VehicleImage, DamageReport, SecurityAlert
from app.schemas.schemas import DamageReportOut, InspectionComparisonOut
from app.core.security import require_roles
from app.core.config import settings
from app.ai_models.damage_detection.damage_detection import VehicleDamageDetector
from app.ai_models.damage_detection.image_processing import VehicleImageComparator
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/inspection", tags=["Inspection & AI Damage Assessment"])

detector = VehicleDamageDetector()
comparator = VehicleImageComparator(detector)

@router.post("/upload/{ticket_id}")
async def upload_inspection_image(
    ticket_id: int,
    phase: str = Form("check_in"),  # check_in, check_out
    angle: str = Form("front"),     # front, rear, left, right, interior
    file: UploadFile = File(...),
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Upload a vehicle inspection photograph (front, rear, left, right, interior),
    automatically run AI damage detection, and record findings in the database.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Valet ticket not found.")

    # Validate file extension
    ext = Path(file.filename or "photo.jpg").suffix.lower() or ".jpg"
    if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
        raise HTTPException(status_code=400, detail="Invalid image format. Allowed: JPG, PNG, WEBP.")

    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)

    filename = f"ticket_{ticket_id}_{phase}_{angle}_{int(datetime.now().timestamp())}{ext}"
    saved_path = upload_dir / filename

    with open(saved_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    static_file_path = f"/{settings.UPLOAD_DIR}/{filename}"

    # 1. Save Image Record linked to both ticket and vehicle
    img_record = VehicleImage(
        ticket_id=ticket.id,
        vehicle_id=ticket.vehicle_id,
        phase=phase,
        angle=angle,
        file_path=static_file_path,
        uploaded_at=datetime.now(timezone.utc)
    )
    db.add(img_record)
    db.commit()
    db.refresh(img_record)

    # 2. Run Automated AI Damage Detection
    try:
        detected_damages, annotated_path, detection_mode = detector.detect_damages(str(saved_path))
        static_annotated_path = f"/static/inspections/{Path(annotated_path).name}"

        # Persist detected damage items
        saved_damage_reports = []
        for dmg in detected_damages:
            dr = DamageReport(
                ticket_id=ticket.id,
                image_id=img_record.id,
                phase=phase,
                angle=angle,
                damage_type=dmg["damage_type"],
                severity=dmg["severity"],
                confidence_score=dmg["confidence_score"],
                bounding_box=json.dumps(dmg["bounding_box"]),
                is_new_damage=False,
                detection_method=detection_mode,
                annotated_image_path=static_annotated_path,
                comparison_summary=f"Detected {dmg['severity']} {dmg['damage_type']} during {phase} visual inspection.",
                created_at=datetime.now(timezone.utc)
            )
            db.add(dr)
            saved_damage_reports.append(dr)

        db.commit()

        # Update ticket check-in time if first check-in image
        if phase == "check_in" and ticket.status == "requested":
            ticket.status = "checked_in"
            ticket.check_in_time = datetime.now(timezone.utc)
            db.commit()

        return {
            "message": "Image uploaded and AI condition scan completed.",
            "image_id": img_record.id,
            "file_path": static_file_path,
            "annotated_image_path": static_annotated_path,
            "detection_mode": detection_mode,
            "damages_found_count": len(detected_damages),
            "damages": detected_damages
        }

    except Exception as e:
        print(f"[AI INSPECTION ERROR] {e}")
        return {
            "message": "Image uploaded successfully (AI scan warning).",
            "image_id": img_record.id,
            "file_path": static_file_path,
            "damages_found_count": 0,
            "damages": []
        }

@router.delete("/image/{image_id}")
def delete_inspection_image(
    image_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Delete an inspection photo before/after submission."""
    img = db.query(VehicleImage).filter(VehicleImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found.")
    db.delete(img)
    db.commit()
    return {"message": "Photo removed."}


@router.get("/ticket/{ticket_id}")
def get_ticket_inspection_report(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve full visual inspection records, uploaded images, and damage assessments for a ticket."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    images = db.query(VehicleImage).filter(VehicleImage.ticket_id == ticket_id).all()
    damages = db.query(DamageReport).filter(DamageReport.ticket_id == ticket_id).all()

    return {
        "ticket_id": ticket.id,
        "ticket_uuid": ticket.ticket_uuid,
        "vehicle": {
            "plate": ticket.vehicle.license_plate,
            "make": ticket.vehicle.make,
            "model": ticket.vehicle.model,
            "color": ticket.vehicle.color
        },
        "total_images_captured": len(images),
        "total_damages_recorded": len(damages),
        "images": [
            {
                "id": img.id,
                "phase": img.phase,
                "angle": img.angle,
                "url": img.file_path,
                "uploaded_at": img.uploaded_at
            }
            for img in images
        ],
        "damage_reports": [
            {
                "id": dr.id,
                "phase": dr.phase,
                "angle": dr.angle,
                "damage_type": dr.damage_type,
                "severity": dr.severity,
                "confidence_score": dr.confidence_score,
                "bounding_box": json.loads(dr.bounding_box) if dr.bounding_box else None,
                "is_new_damage": dr.is_new_damage,
                "detection_method": dr.detection_method,
                "annotated_image_url": dr.annotated_image_path,
                "summary": dr.comparison_summary
            }
            for dr in damages
        ]
    }

@router.post("/compare/{ticket_id}", response_model=InspectionComparisonOut)
def compare_checkin_checkout_damages(
    ticket_id: int,
    angle: str = Form("front"),
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Executes automated image alignment and differential comparison between
    Check-in and Check-out images for a specific vehicle perspective angle.
    """
    checkin_img = db.query(VehicleImage).filter(
        VehicleImage.ticket_id == ticket_id,
        VehicleImage.phase == "check_in",
        VehicleImage.angle == angle
    ).first()

    checkout_img = db.query(VehicleImage).filter(
        VehicleImage.ticket_id == ticket_id,
        VehicleImage.phase == "check_out",
        VehicleImage.angle == angle
    ).first()

    if not checkin_img or not checkout_img:
        raise HTTPException(
            status_code=400,
            detail=f"Both Check-In and Check-Out photographs are required for angle '{angle}' to perform comparison."
        )

    # Clean local paths
    p_checkin = checkin_img.file_path.lstrip("/")
    p_checkout = checkout_img.file_path.lstrip("/")

    comparison_result = comparator.compare_checkin_checkout(
        checkin_img_path=p_checkin,
        checkout_img_path=p_checkout,
        ticket_id=ticket_id,
        angle=angle
    )

    # If new damages are detected, record them in DB and dispatch a security alert
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    new_damages_list = []

    for nd in comparison_result["new_damages_detected"]:
        nd_report = DamageReport(
            ticket_id=ticket_id,
            image_id=checkout_img.id,
            phase="check_out",
            angle=angle,
            damage_type=nd["damage_type"],
            severity=nd["severity"],
            confidence_score=nd["confidence_score"],
            bounding_box=json.dumps(nd["bounding_box"]),
            is_new_damage=True,
            detection_method="SSIM_Differential_Comparator",
            annotated_image_path=comparison_result["comparison_image_url"],
            comparison_summary=f"NEW {nd['severity']} {nd['damage_type']} detected during checkout (absent at check-in).",
            created_at=datetime.now(timezone.utc)
        )
        db.add(nd_report)
        new_damages_list.append(nd_report)

    if comparison_result["total_new_damages"] > 0:
        NotificationService.dispatch_security_alert(
            db,
            ticket_id=ticket_id,
            vehicle_id=ticket.vehicle_id,
            alert_type="damage_detected",
            severity="high",
            title=f"NEW DAMAGE DETECTED: Vehicle {ticket.vehicle.license_plate}",
            description=(
                f"Automated checkout inspection flagged {comparison_result['total_new_damages']} new "
                f"damage anomaly on the {angle} panel that was not present during initial check-in."
            )
        )

    db.commit()

    return {
        "ticket_id": ticket_id,
        "pre_existing_damages": [
            DamageReportOut(
                id=i, ticket_id=ticket_id, phase="check_in", angle=angle,
                damage_type=d["damage_type"], severity=d["severity"],
                confidence_score=d["confidence_score"], bounding_box=json.dumps(d["bounding_box"]),
                is_new_damage=False, detection_method="YOLOv8_CV_Hybrid",
                annotated_image_path="", comparison_summary="", created_at=datetime.now(timezone.utc)
            ) for i, d in enumerate(comparison_result["pre_existing_damages"], 1)
        ],
        "new_damages_detected": [
            DamageReportOut(
                id=i, ticket_id=ticket_id, phase="check_out", angle=angle,
                damage_type=d["damage_type"], severity=d["severity"],
                confidence_score=d["confidence_score"], bounding_box=json.dumps(d["bounding_box"]),
                is_new_damage=True, detection_method="SSIM_Differential_Comparator",
                annotated_image_path=comparison_result["comparison_image_url"],
                comparison_summary="", created_at=datetime.now(timezone.utc)
            ) for i, d in enumerate(comparison_result["new_damages_detected"], 100)
        ],
        "total_new_damages": comparison_result["total_new_damages"],
        "structural_similarity_score": comparison_result["structural_similarity_score"],
        "status": comparison_result["status"],
        "comparison_image_url": comparison_result["comparison_image_url"]
    }


@router.post("/{ticket_id}/decision")
def submit_inspection_decision(
    ticket_id: int,
    payload: dict,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Customer approves or disputes the entry vehicle inspection (per README workflow)."""
    from app.models.models import ActivityLog
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Valet ticket not found.")
    if current_user["role"] == "customer" and ticket.customer_id != int(current_user["sub"]):
        raise HTTPException(status_code=403, detail="Unauthorized access to this ticket.")

    decision = str(payload.get("decision", "")).lower().strip()
    if decision not in ["approved", "disputed"]:
        raise HTTPException(status_code=400, detail="Decision must be 'approved' or 'disputed'.")

    notes = str(payload.get("notes", "")).strip()
    action = "INSPECTION_APPROVED" if decision == "approved" else "INSPECTION_DISPUTED"

    NotificationService.log_activity(
        db,
        action=action,
        user_id=int(current_user["sub"]),
        entity_type="valet_ticket",
        entity_id=ticket.id,
        details=f"Customer {decision} entry inspection for {ticket.ticket_uuid}. {notes}".strip()
    )

    return {
        "ticket_id": ticket.id,
        "ticket_uuid": ticket.ticket_uuid,
        "decision": decision,
        "notes": notes,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }


@router.get("/{ticket_id}/decision")
def get_inspection_decision(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Get latest customer inspection approval/dispute status for a ticket."""
    from app.models.models import ActivityLog
    log = (
        db.query(ActivityLog)
        .filter(
            ActivityLog.entity_type == "valet_ticket",
            ActivityLog.entity_id == ticket_id,
            ActivityLog.action.in_(["INSPECTION_APPROVED", "INSPECTION_DISPUTED"])
        )
        .order_by(ActivityLog.created_at.desc())
        .first()
    )
    if not log:
        return {"ticket_id": ticket_id, "decision": "pending", "notes": "", "updated_at": None}
    decision = "approved" if log.action == "INSPECTION_APPROVED" else "disputed"
    return {
        "ticket_id": ticket_id,
        "decision": decision,
        "notes": log.details,
        "updated_at": log.created_at.isoformat() if log.created_at else None
    }
