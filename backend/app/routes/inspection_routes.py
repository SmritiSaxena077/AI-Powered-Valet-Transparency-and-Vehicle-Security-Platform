import os
import shutil
import json
from pathlib import Path
from typing import List, Optional, Tuple
from datetime import datetime, timezone
import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import (
    ValetTicket, VehicleInspection, VehicleImage, DamageReport,
    SecurityAlert, ValetStaff, DamageComparisonReport
)
from app.schemas.schemas import DamageReportOut, InspectionComparisonOut
from app.core.security import require_roles
from app.core.config import settings
from app.ai_models.damage_detection.damage_detection import VehicleDamageDetector
from app.ai_models.damage_detection.image_processing import VehicleImageComparator
from app.services.notification_service import NotificationService
from app.services.storage_service import StorageService

router = APIRouter(prefix="/api/inspection", tags=["Inspection & AI Damage Assessment"])

detector = VehicleDamageDetector()
comparator = VehicleImageComparator(detector)

CORE_INSPECTION_ANGLES = (
    "front",
    "rear",
    "left",
    "right",
    "bonnet_windshield",
    "wheels_tyres",
)
ALLOWED_INSPECTION_ANGLES = CORE_INSPECTION_ANGLES + ("interior", "damage")


def _normalize_phase_and_type(raw_phase: str, raw_type: Optional[str] = None) -> Tuple[str, str]:
    t_val = (raw_type or "").strip().upper()
    if t_val == "EXIT":
        return "after_handover", "EXIT"
    if t_val == "ENTRY":
        return "before_parking", "ENTRY"
    val = (raw_phase or "before_parking").strip().lower()
    if val in ("check_out", "after", "after_handover", "exit"):
        return "after_handover", "EXIT"
    return "before_parking", "ENTRY"


def _evaluate_capture_quality(image_path: str) -> Tuple[float, str, Optional[str]]:
    """
    Real OpenCV quality check for blur (Laplacian variance) and exposure (HSV brightness)
    so employees get immediate retake guidance for unusable inspection photos.
    """
    img = cv2.imread(image_path)
    if img is None:
        return 0.0, "unreadable", "Unable to decode image file. Please capture again."
    h, w = img.shape[:2]
    if h < 60 or w < 60:
        return 0.25, "low_resolution", "Image resolution is too small for reliable damage detection."

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    brightness = float(np.mean(hsv[:, :, 2]))

    warnings = []
    status_lbl = "good"
    if lap_var < 25.0 and min(h, w) >= 240:
        status_lbl = "blurry"
        warnings.append("Photo appears slightly blurry; hold steady for sharper inspection detail.")
    if brightness < 35.0:
        status_lbl = "too_dark" if status_lbl == "good" else status_lbl
        warnings.append("Lighting is very dark; capture in brighter lighting if possible.")
    elif brightness > 240.0:
        status_lbl = "overexposed" if status_lbl == "good" else status_lbl
        warnings.append("Strong glare/overexposure detected; adjust angle slightly to reduce reflections.")

    sharp_score = min(1.0, lap_var / 150.0) if lap_var > 0 else 0.0
    bright_penalty = 0.0 if (35.0 <= brightness <= 240.0) else 0.25
    quality_score = round(max(0.1, min(1.0, 0.45 + 0.55 * sharp_score - bright_penalty)), 2)
    return quality_score, status_lbl, (" ".join(warnings) if warnings else None)


def _resolve_employee_code(db: Session, current_user: dict) -> str:
    user_id = int(current_user["sub"])
    sp = db.query(ValetStaff).filter(ValetStaff.user_id == user_id).first()
    if sp and sp.employee_code:
        return sp.employee_code
    role = str(current_user.get("role", "")).lower()
    return "SUPER-ADMIN" if role in ("admin", "super_admin") else f"USR-{user_id}"


def _get_or_create_inspection(
    db: Session,
    ticket: ValetTicket,
    inspection_type: str,
    employee_code: str,
    user_id: int,
) -> VehicleInspection:
    existing = (
        db.query(VehicleInspection)
        .filter(
            VehicleInspection.ticket_id == ticket.id,
            VehicleInspection.inspection_type == inspection_type,
        )
        .order_by(VehicleInspection.id.asc())
        .first()
    )
    if existing:
        return existing
    insp = VehicleInspection(
        ticket_id=ticket.id,
        vehicle_id=ticket.vehicle_id,
        inspection_type=inspection_type,
        employee_id=employee_code,
        employee_user_id=user_id,
        status="in_progress",
        created_at=datetime.now(timezone.utc),
    )
    db.add(insp)
    db.commit()
    db.refresh(insp)
    return insp


@router.post("/upload/{ticket_id}")
async def upload_inspection_image(
    ticket_id: int,
    phase: str = Form("before_parking"),           # before_parking / after_handover
    inspection_type: Optional[str] = Form(None),   # ENTRY / EXIT
    angle: str = Form("front"),                    # front, rear, left, right, bonnet_windshield, wheels_tyres, interior, damage
    damage_notes: Optional[str] = Form(None),
    file: UploadFile = File(...),
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Phase 1: Capture & preserve ENTRY / EXIT vehicle inspection photographs against vehicle_id,
    ticket_id, inspection_id, employee_id, camera angle, UTC timestamp, and quality score.
    Never overwrites existing ENTRY photographs.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Valet ticket not found.")

    norm_phase, norm_type = _normalize_phase_and_type(phase, inspection_type)
    clean_angle = (angle or "front").strip().lower()
    if clean_angle not in ALLOWED_INSPECTION_ANGLES:
        clean_angle = "damage"

    ext = Path(file.filename or "photo.jpg").suffix.lower() or ".jpg"
    if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
        raise HTTPException(status_code=400, detail="Invalid image format. Allowed: JPG, PNG, WEBP.")

    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)

    user_id = int(current_user["sub"])
    employee_code = _resolve_employee_code(db, current_user)
    inspection = _get_or_create_inspection(db, ticket, norm_type, employee_code, user_id)

    ts_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    filename = f"veh_{ticket.vehicle_id}_tkt_{ticket_id}_{norm_type.lower()}_{clean_angle}_{ts_ms}{ext}"
    saved_path = upload_dir / filename

    with open(saved_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    quality_score, quality_status, quality_warning = _evaluate_capture_quality(str(saved_path))
    stored_url, storage_backend = StorageService.save_vehicle_photo(saved_path, filename)

    img_record = VehicleImage(
        ticket_id=ticket.id,
        vehicle_id=ticket.vehicle_id,
        inspection_id=inspection.id,
        inspection_type=norm_type,
        phase=norm_phase,
        angle=clean_angle,
        file_path=stored_url,
        storage_backend=storage_backend,
        employee_id=employee_code,
        employee_user_id=user_id,
        quality_score=quality_score,
        quality_status=quality_status,
        capture_warnings=quality_warning,
        damage_notes=damage_notes.strip() if damage_notes else None,
        uploaded_at=datetime.now(timezone.utc)
    )
    db.add(img_record)
    db.commit()
    db.refresh(img_record)

    # Run initial visual scan + image suitability / vehicle / screen validation
    try:
        scan = detector.detect_with_validation(str(saved_path), angle=clean_angle)
        detected_damages = scan["damages"]
        annotated_path = scan["annotated_path"]
        detection_mode = scan["detection_mode"]
        validation = scan["validation"]

        if not validation.get("is_suitable", True):
            quality_status = str(validation.get("quality_status") or quality_status)
            retake_warnings = validation.get("warnings") or []
            if retake_warnings:
                quality_warning = "Retake requested: " + " ".join(retake_warnings)
            img_record.quality_status = quality_status
            img_record.capture_warnings = quality_warning
            db.commit()

        static_annotated_path = f"/static/inspections/{Path(annotated_path).name}"

        is_verified_ai = detection_mode.startswith("YOLO") or detection_mode == "ROBOFLOW_API"
        for dmg in detected_damages:
            cls_lbl = (
                ("PRE-EXISTING DAMAGE" if is_verified_ai else "INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED")
                if norm_type == "ENTRY"
                else "PENDING_COMPARISON"
            )
            part_disp = dmg.get("part_display") or dmg.get("vehicle_part") or clean_angle
            summary_lbl = (
                f"Detected {dmg['severity']} {dmg['damage_type']} on {part_disp} during {norm_type} inspection."
                if is_verified_ai
                else f"CV candidate ({dmg['damage_type']}) on {part_disp} during {norm_type} scan \u2014 verify at EXIT."
            )
            dr = DamageReport(
                ticket_id=ticket.id,
                image_id=img_record.id,
                phase=norm_phase,
                angle=clean_angle,
                vehicle_part=dmg.get("vehicle_part"),
                damage_type=dmg["damage_type"],
                severity=dmg["severity"],
                confidence_score=dmg["confidence_score"],
                part_confidence=dmg.get("part_confidence"),
                bounding_box=json.dumps(dmg["bounding_box"]),
                damage_coordinates=json.dumps(dmg.get("damage_coordinates")) if dmg.get("damage_coordinates") else None,
                segmentation_mask=json.dumps(dmg.get("mask_polygon")) if dmg.get("mask_polygon") else None,
                is_new_damage=False,
                classification_status=cls_lbl,
                detection_method=detection_mode,
                annotated_image_path=static_annotated_path,
                comparison_summary=summary_lbl,
                created_at=datetime.now(timezone.utc)
            )
            db.add(dr)

        db.commit()

        if norm_type == "ENTRY" and ticket.status == "requested":
            ticket.status = "checked_in"
            ticket.check_in_time = datetime.now(timezone.utc)
            db.commit()

        return {
            "message": f"{norm_type} inspection photo captured and preserved.",
            "image_id": img_record.id,
            "inspection_id": inspection.id,
            "inspection_type": norm_type,
            "ticket_id": ticket.id,
            "vehicle_id": ticket.vehicle_id,
            "employee_id": employee_code,
            "phase": norm_phase,
            "angle": clean_angle,
            "detected_angle": validation.get("estimated_angle"),
            "vehicle_detected": validation.get("vehicle_detected", True),
            "retake_required": validation.get("retake_required", False),
            "file_path": stored_url,
            "storage_backend": storage_backend,
            "quality_score": quality_score,
            "quality_status": quality_status,
            "quality_warning": quality_warning,
            "annotated_image_path": static_annotated_path,
            "detection_mode": detection_mode,
            "damages_found_count": len(detected_damages),
            "damages": detected_damages,
            "uploaded_at": img_record.uploaded_at.isoformat() if img_record.uploaded_at else None,
        }

    except Exception as e:
        print(f"[AI INSPECTION ERROR] {e}")
        return {
            "message": f"{norm_type} image preserved (AI scan warning).",
            "image_id": img_record.id,
            "inspection_id": inspection.id,
            "inspection_type": norm_type,
            "ticket_id": ticket.id,
            "vehicle_id": ticket.vehicle_id,
            "employee_id": employee_code,
            "phase": norm_phase,
            "angle": clean_angle,
            "file_path": stored_url,
            "storage_backend": storage_backend,
            "quality_score": quality_score,
            "quality_status": quality_status,
            "quality_warning": quality_warning,
            "damages_found_count": 0,
            "damages": [],
            "uploaded_at": img_record.uploaded_at.isoformat() if img_record.uploaded_at else None,
        }

@router.delete("/image/{image_id}")
def delete_inspection_image(
    image_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Delete an inspection photo; protects original ENTRY evidence once EXIT inspection starts."""
    img = db.query(VehicleImage).filter(VehicleImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found.")
    _, norm_type = _normalize_phase_and_type(img.phase, img.inspection_type)
    if norm_type == "ENTRY":
        exit_exists = (
            db.query(VehicleInspection)
            .filter(VehicleInspection.ticket_id == img.ticket_id, VehicleInspection.inspection_type == "EXIT")
            .first()
        )
        if exit_exists:
            raise HTTPException(status_code=400, detail="Original ENTRY photographs are locked once EXIT inspection has started.")
    db.delete(img)
    db.commit()
    return {"message": "Photo removed."}


@router.get("/ticket/{ticket_id}")
def get_ticket_inspection_report(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve ENTRY vs EXIT inspections, photographs (with quality & employee metadata), and side-by-side pairs."""
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    images = (
        db.query(VehicleImage)
        .filter(VehicleImage.ticket_id == ticket_id)
        .order_by(VehicleImage.uploaded_at.asc())
        .all()
    )
    inspections = (
        db.query(VehicleInspection)
        .filter(VehicleInspection.ticket_id == ticket_id)
        .order_by(VehicleInspection.created_at.asc())
        .all()
    )
    damages = db.query(DamageReport).filter(DamageReport.ticket_id == ticket_id).all()

    entry_insp = next((i for i in inspections if i.inspection_type == "ENTRY"), None)
    exit_insp = next((i for i in inspections if i.inspection_type == "EXIT"), None)

    before_photos = []
    after_photos = []
    all_images = []
    for img in images:
        norm_phase, norm_type = _normalize_phase_and_type(img.phase, img.inspection_type)
        item = {
            "id": img.id,
            "vehicle_id": img.vehicle_id,
            "ticket_id": img.ticket_id,
            "inspection_id": img.inspection_id,
            "inspection_type": norm_type,
            "phase": norm_phase,
            "angle": img.angle,
            "url": img.file_path,
            "storage_backend": img.storage_backend,
            "employee_id": img.employee_id,
            "quality_score": img.quality_score,
            "quality_status": img.quality_status or "good",
            "capture_warnings": img.capture_warnings,
            "damage_notes": img.damage_notes,
            "uploaded_at": img.uploaded_at.isoformat() if img.uploaded_at else None,
        }
        all_images.append(item)
        if norm_type == "EXIT":
            after_photos.append(item)
        else:
            before_photos.append(item)

    entry_angles_captured = {p["angle"] for p in before_photos}
    exit_angles_captured = {p["angle"] for p in after_photos}
    missing_entry_angles = [a for a in CORE_INSPECTION_ANGLES if a not in entry_angles_captured]
    missing_exit_angles = [a for a in CORE_INSPECTION_ANGLES if a not in exit_angles_captured]

    # Side-by-side pairs per angle across all 6 core + close-up angles
    side_by_side = []
    for ang in ALLOWED_INSPECTION_ANGLES:
        b = [p for p in before_photos if p["angle"] == ang]
        a = [p for p in after_photos if p["angle"] == ang]
        if b or a:
            side_by_side.append({
                "angle": ang,
                "before": b[-1] if b else None,
                "after": a[-1] if a else None,
            })

    def _serialize_insp(insp: Optional[VehicleInspection]):
        if not insp:
            return None
        return {
            "id": insp.id,
            "inspection_type": insp.inspection_type,
            "employee_id": insp.employee_id,
            "status": insp.status,
            "created_at": insp.created_at.isoformat() if insp.created_at else None,
            "reviewed_at": insp.reviewed_at.isoformat() if insp.reviewed_at else None,
        }

    return {
        "ticket_id": ticket.id,
        "vehicle_id": ticket.vehicle_id,
        "ticket_uuid": ticket.ticket_uuid,
        "vehicle": {
            "plate": ticket.vehicle.license_plate,
            "make": ticket.vehicle.make,
            "model": ticket.vehicle.model,
            "color": ticket.vehicle.color
        },
        "entry_inspection": _serialize_insp(entry_insp),
        "exit_inspection": _serialize_insp(exit_insp),
        "required_angles": list(CORE_INSPECTION_ANGLES),
        "missing_entry_angles": missing_entry_angles,
        "missing_exit_angles": missing_exit_angles,
        "total_images_captured": len(images),
        "total_damages_recorded": len(damages),
        "before_parking_photos": before_photos,
        "after_handover_photos": after_photos,
        "side_by_side_comparison": side_by_side,
        "images": all_images,
        "latest_comparison_report": _serialize_comparison_report(
            db.query(DamageComparisonReport)
            .filter(DamageComparisonReport.ticket_id == ticket_id)
            .order_by(DamageComparisonReport.created_at.desc(), DamageComparisonReport.id.desc())
            .first()
        ),
        "damage_reports": [
            {
                "id": dr.id,
                "phase": dr.phase,
                "angle": dr.angle,
                "vehicle_part": dr.vehicle_part,
                "damage_type": dr.damage_type,
                "severity": dr.severity,
                "confidence_score": dr.confidence_score,
                "part_confidence": dr.part_confidence,
                "bounding_box": json.loads(dr.bounding_box) if dr.bounding_box else None,
                "damage_coordinates": json.loads(dr.damage_coordinates) if dr.damage_coordinates else None,
                "classification_status": dr.classification_status,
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
    checkin_img = (
        db.query(VehicleImage)
        .filter(
            VehicleImage.ticket_id == ticket_id,
            VehicleImage.phase.in_(["check_in", "before_parking"]),
            VehicleImage.angle == angle
        )
        .order_by(VehicleImage.uploaded_at.desc())
        .first()
    )

    checkout_img = (
        db.query(VehicleImage)
        .filter(
            VehicleImage.ticket_id == ticket_id,
            VehicleImage.phase.in_(["check_out", "after_handover"]),
            VehicleImage.angle == angle
        )
        .order_by(VehicleImage.uploaded_at.desc())
        .first()
    )

    if not checkin_img or not checkout_img:
        raise HTTPException(
            status_code=400,
            detail=f"Both ENTRY and EXIT photographs are required for angle '{angle}' to perform comparison."
        )

    p_checkin = StorageService.ensure_local_image_path(checkin_img.file_path)
    p_checkout = StorageService.ensure_local_image_path(checkout_img.file_path)
    if not p_checkin or not p_checkout:
        raise HTTPException(
            status_code=400,
            detail=f"Unable to read stored ENTRY/EXIT image files for angle '{angle}'."
        )

    comparison_result = comparator.compare_checkin_checkout(
        checkin_img_path=p_checkin,
        checkout_img_path=p_checkout,
        ticket_id=ticket_id,
        angle=angle
    )

    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()

    # Clear prior comparison-derived checkout alerts/findings for this angle before storing refreshed comparison
    db.query(DamageReport).filter(
        DamageReport.ticket_id == ticket_id,
        DamageReport.phase == "check_out",
        DamageReport.angle == angle,
        DamageReport.detection_method == "ALIGNED_AI_COMPARATOR",
    ).delete(synchronize_session=False)

    def _to_out_list(rows, phase_lbl: str, start_idx: int, is_new: bool):
        out = []
        for idx, d in enumerate(rows, start_idx):
            out.append(
                DamageReportOut(
                    id=idx,
                    ticket_id=ticket_id,
                    phase=phase_lbl,
                    angle=angle,
                    vehicle_part=d.get("vehicle_part"),
                    damage_type=d["damage_type"],
                    severity=d["severity"],
                    confidence_score=d["confidence_score"],
                    part_confidence=d.get("part_confidence"),
                    bounding_box=json.dumps(d.get("aligned_bounding_box") or d["bounding_box"]),
                    damage_coordinates=json.dumps(d.get("damage_coordinates")) if d.get("damage_coordinates") else None,
                    classification_status=d.get("classification_status"),
                    is_new_damage=is_new,
                    detection_method="ALIGNED_AI_COMPARATOR",
                    annotated_image_path=comparison_result["comparison_image_url"] if is_new else "",
                    comparison_summary=d.get("comparison_reason") or "",
                    created_at=datetime.now(timezone.utc),
                )
            )
        return out

    for nd in comparison_result["new_damages_detected"]:
        part_disp = nd.get("part_display") or nd.get("vehicle_part") or angle
        db.add(DamageReport(
            ticket_id=ticket_id,
            image_id=checkout_img.id,
            phase="check_out",
            angle=angle,
            vehicle_part=nd.get("vehicle_part"),
            damage_type=nd["damage_type"],
            severity=nd["severity"],
            confidence_score=nd["confidence_score"],
            part_confidence=nd.get("part_confidence"),
            bounding_box=json.dumps(nd.get("aligned_bounding_box") or nd["bounding_box"]),
            damage_coordinates=json.dumps(nd.get("damage_coordinates")) if nd.get("damage_coordinates") else None,
            is_new_damage=True,
            classification_status="NEW DAMAGE DETECTED",
            detection_method="ALIGNED_AI_COMPARATOR",
            annotated_image_path=comparison_result["comparison_image_url"],
            comparison_summary=f"New {nd['severity']} {nd['damage_type']} on {part_disp} (absent at ENTRY).",
            created_at=datetime.now(timezone.utc)
        ))

    for unc in comparison_result.get("uncertain_findings", []):
        db.add(DamageReport(
            ticket_id=ticket_id,
            image_id=checkout_img.id,
            phase="check_out",
            angle=angle,
            vehicle_part=unc.get("vehicle_part"),
            damage_type=unc["damage_type"],
            severity=unc["severity"],
            confidence_score=unc["confidence_score"],
            part_confidence=unc.get("part_confidence"),
            bounding_box=json.dumps(unc.get("aligned_bounding_box") or unc["bounding_box"]),
            damage_coordinates=json.dumps(unc.get("damage_coordinates")) if unc.get("damage_coordinates") else None,
            is_new_damage=False,
            classification_status="INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED",
            detection_method="ALIGNED_AI_COMPARATOR",
            annotated_image_path=comparison_result["comparison_image_url"],
            comparison_summary=unc.get("comparison_reason") or "Inconclusive EXIT comparison; manual verification requested.",
            created_at=datetime.now(timezone.utc)
        ))

    if comparison_result["total_new_damages"] > 0:
        parts_list = ", ".join(sorted({str(d.get("part_display") or d.get("vehicle_part") or angle) for d in comparison_result["new_damages_detected"]}))
        NotificationService.dispatch_security_alert(
            db,
            ticket_id=ticket_id,
            vehicle_id=ticket.vehicle_id,
            alert_type="damage_detected",
            severity="high",
            title=f"NEW DAMAGE DETECTED: Vehicle {ticket.vehicle.license_plate}",
            description=(
                f"AI EXIT comparison detected {comparison_result['total_new_damages']} new damage finding(s) on {parts_list} "
                f"that were not present in the aligned ENTRY photo."
            )
        )

    db.commit()

    return {
        "ticket_id": ticket_id,
        "angle": angle,
        "overall_classification": comparison_result["overall_classification"],
        "alignment_quality": comparison_result["alignment_quality"],
        "inlier_count": comparison_result["inlier_count"],
        "quality_notes": comparison_result["quality_notes"],
        "pre_existing_damages": _to_out_list(comparison_result["pre_existing_damages"], "check_in", 1, False),
        "new_damages_detected": _to_out_list(comparison_result["new_damages_detected"], "check_out", 100, True),
        "uncertain_findings": _to_out_list(comparison_result.get("uncertain_findings", []), "check_out", 200, False),
        "total_new_damages": comparison_result["total_new_damages"],
        "structural_similarity_score": comparison_result["structural_similarity_score"],
        "status": comparison_result["status"],
        "comparison_image_url": comparison_result["comparison_image_url"]
    }


def _serialize_comparison_report(rep: Optional[DamageComparisonReport]) -> Optional[dict]:
    if not rep:
        return None
    return {
        "id": rep.id,
        "has_report": True,
        "ticket_id": rep.ticket_id,
        "vehicle_id": rep.vehicle_id,
        "entry_inspection_id": rep.entry_inspection_id,
        "exit_inspection_id": rep.exit_inspection_id,
        "overall_status": rep.overall_status,
        "existing_damages": json.loads(rep.existing_damages_json) if rep.existing_damages_json else [],
        "possible_new_damages": json.loads(rep.new_damages_json) if rep.new_damages_json else [],
        "uncertain_findings": json.loads(rep.uncertain_items_json) if rep.uncertain_items_json else [],
        "unchanged_parts": json.loads(rep.unchanged_parts_json) if rep.unchanged_parts_json else [],
        "evidence_pairs": json.loads(rep.evidence_pairs_json) if rep.evidence_pairs_json else [],
        "report_text": rep.report_text,
        "confirmed": rep.confirmed_at is not None,
        "confirmed_by_employee_id": rep.confirmed_by_employee_id,
        "confirmed_at": rep.confirmed_at.isoformat() if rep.confirmed_at else None,
        "employee_notes": rep.employee_notes,
        "created_at": rep.created_at.isoformat() if rep.created_at else None,
    }


@router.post("/compare-all/{ticket_id}")
def generate_full_comparison_report(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Phase 6: Runs automated before-and-after AI comparison across ALL matched ENTRY vs EXIT
    angles, builds the structured Damage Comparison Report with photographic evidence, and persists it.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    images = (
        db.query(VehicleImage)
        .filter(VehicleImage.ticket_id == ticket_id)
        .order_by(VehicleImage.uploaded_at.asc())
        .all()
    )
    entry_by_angle = {}
    exit_by_angle = {}
    for img in images:
        _, itype = _normalize_phase_and_type(img.phase, img.inspection_type)
        if itype == "EXIT":
            exit_by_angle[img.angle] = img
        else:
            entry_by_angle[img.angle] = img

    if not entry_by_angle or not exit_by_angle:
        raise HTTPException(
            status_code=400,
            detail="Capture at least one BEFORE (ENTRY) and one AFTER (EXIT) photograph to generate the AI comparison report.",
        )

    matched_angles = [a for a in ALLOWED_INSPECTION_ANGLES if a in entry_by_angle and a in exit_by_angle]
    angle_pairs = [(a, a) for a in matched_angles]
    cross_angle_fallback = False
    if not angle_pairs:
        first_in = next(iter(entry_by_angle.keys()))
        first_out = next(iter(exit_by_angle.keys()))
        angle_pairs = [(first_in, first_out)]
        cross_angle_fallback = True

    all_existing = []
    all_new = []
    all_uncertain = []
    evidence_pairs = []
    inspected_clean_parts = set()

    angle_parts_map = {
        "front": ["Front bumper", "Bonnet", "Windshield", "Left mirror", "Right mirror"],
        "rear": ["Rear bumper", "Rear windshield"],
        "left": ["Left front door", "Left rear door", "Front-left wheel", "Rear-left wheel"],
        "right": ["Right front door", "Right rear door", "Front-right wheel", "Rear-right wheel"],
        "bonnet_windshield": ["Bonnet", "Windshield", "Roof"],
        "wheels_tyres": ["Front-left wheel", "Front-right wheel", "Rear-left wheel", "Rear-right wheel"],
    }

    # Refresh comparator checkout records cleanly across matched angles
    db.query(DamageReport).filter(
        DamageReport.ticket_id == ticket_id,
        DamageReport.phase == "check_out",
        DamageReport.detection_method == "ALIGNED_AI_COMPARATOR",
    ).delete(synchronize_session=False)

    for entry_ang, exit_ang in angle_pairs:
        ang = exit_ang
        in_img = entry_by_angle[entry_ang]
        out_img = exit_by_angle[exit_ang]
        p_in = StorageService.ensure_local_image_path(in_img.file_path)
        p_out = StorageService.ensure_local_image_path(out_img.file_path)
        if not p_in or not p_out:
            all_uncertain.append({
                "angle": ang,
                "vehicle_part": ang,
                "damage_type": "unreadable_image",
                "confidence_score": 0.0,
                "reason": f"Could not access ENTRY/EXIT photograph files for {ang}.",
            })
            continue

        res = comparator.compare_checkin_checkout(p_in, p_out, ticket_id=ticket_id, angle=ang)
        notes_list = list(res.get("quality_notes") or [])
        if cross_angle_fallback:
            notes_list.append(
                f"Angle mismatch: BEFORE angle '{entry_ang}' does not match AFTER angle '{exit_ang}'. Capture matching angles for reliable comparison."
            )
            res["quality_notes"] = notes_list
            # Never silently mark a cross-angle comparison as NO NEW DAMAGE DETECTED
            if "NEW DAMAGE" not in res["overall_classification"] or res["overall_classification"] == "NO NEW DAMAGE DETECTED":
                res["overall_classification"] = "INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED"
                res["new_damages_detected"] = []

        evidence_pairs.append({
            "angle": f"{entry_ang} -> {exit_ang}" if cross_angle_fallback else ang,
            "entry_image_url": in_img.file_path,
            "exit_image_url": out_img.file_path,
            "comparison_image_url": res["comparison_image_url"],
            "classification": res["overall_classification"],
            "ssim_score": res["structural_similarity_score"],
            "quality_notes": notes_list,
        })

        for ex in res["pre_existing_damages"]:
            all_existing.append({
                "angle": ang,
                "vehicle_part": ex.get("vehicle_part") or ang,
                "location": ex.get("location") or "Centre",
                "part_display": ex.get("part_display") or ex.get("vehicle_part") or ang,
                "damage_type": ex["damage_type"],
                "severity": ex["severity"],
                "confidence_score": ex["confidence_score"],
                "bounding_box": ex.get("aligned_bounding_box") or ex.get("bounding_box"),
                "mask_polygon": ex.get("mask_polygon"),
                "entry_image_url": in_img.file_path,
                "exit_image_url": out_img.file_path,
                "comparison_image_url": res["comparison_image_url"],
                "comparison_result": "PRE-EXISTING DAMAGE",
                "classification": "PRE-EXISTING DAMAGE",
            })

        for nd in res["new_damages_detected"]:
            part_disp = nd.get("part_display") or nd.get("vehicle_part") or ang
            all_new.append({
                "angle": ang,
                "vehicle_part": nd.get("vehicle_part") or ang,
                "location": nd.get("location") or "Centre",
                "part_display": part_disp,
                "damage_type": nd["damage_type"],
                "severity": nd["severity"],
                "confidence_score": nd["confidence_score"],
                "bounding_box": nd.get("aligned_bounding_box") or nd.get("bounding_box"),
                "mask_polygon": nd.get("mask_polygon"),
                "entry_image_url": in_img.file_path,
                "exit_image_url": out_img.file_path,
                "comparison_image_url": res["comparison_image_url"],
                "comparison_result": "NEW DAMAGE DETECTED",
                "classification": "NEW DAMAGE DETECTED",
            })
            db.add(DamageReport(
                ticket_id=ticket_id,
                image_id=out_img.id,
                phase="check_out",
                angle=ang,
                vehicle_part=nd.get("vehicle_part"),
                damage_type=nd["damage_type"],
                severity=nd["severity"],
                confidence_score=nd["confidence_score"],
                part_confidence=nd.get("part_confidence"),
                bounding_box=json.dumps(nd.get("aligned_bounding_box") or nd["bounding_box"]),
                damage_coordinates=json.dumps(nd.get("damage_coordinates")) if nd.get("damage_coordinates") else None,
                is_new_damage=True,
                classification_status="NEW DAMAGE DETECTED",
                detection_method="ALIGNED_AI_COMPARATOR",
                annotated_image_path=res["comparison_image_url"],
                comparison_summary=f"New {nd['severity']} {nd['damage_type']} on {part_disp}.",
                created_at=datetime.now(timezone.utc),
            ))

        for unc in res.get("uncertain_findings", []):
            all_uncertain.append({
                "angle": ang,
                "vehicle_part": unc.get("vehicle_part") or ang,
                "location": unc.get("location") or "Centre",
                "part_display": unc.get("part_display") or unc.get("vehicle_part") or ang,
                "damage_type": unc["damage_type"],
                "confidence_score": unc["confidence_score"],
                "bounding_box": unc.get("aligned_bounding_box") or unc.get("bounding_box"),
                "entry_image_url": in_img.file_path,
                "exit_image_url": out_img.file_path,
                "reason": unc.get("comparison_reason") or "Uncertain region; manual inspection requested.",
                "comparison_result": "INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED",
                "classification": "INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED",
            })

        if (res["quality_notes"] or "INCONCLUSIVE" in res["overall_classification"]) and not res.get("uncertain_findings"):
            all_uncertain.append({
                "angle": ang,
                "vehicle_part": ang,
                "location": "Full view",
                "part_display": ang,
                "damage_type": "inconclusive_check",
                "confidence_score": 0.0,
                "reason": " ".join(res["quality_notes"]) if res["quality_notes"] else "Inconclusive comparison; manual inspection required.",
                "comparison_result": "INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED",
                "classification": "INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED",
            })

        if not res["new_damages_detected"] and not res.get("uncertain_findings") and not res["quality_notes"] and not cross_angle_fallback:
            for p in angle_parts_map.get(ang, []):
                inspected_clean_parts.add(p)

    # Unchanged parts = clean parts not carrying new damage
    new_damage_parts = {str(x["vehicle_part"]) for x in all_new}
    unchanged_parts = sorted(p for p in inspected_clean_parts if p not in new_damage_parts)

    if all_new:
        overall_status = "NEW DAMAGE DETECTED"
    elif all_uncertain or cross_angle_fallback:
        overall_status = "INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED"
    elif all_existing:
        overall_status = "PRE-EXISTING DAMAGE"
    else:
        overall_status = "NO NEW DAMAGE DETECTED"

    plate = ticket.vehicle.license_plate if ticket.vehicle else ticket.ticket_uuid
    lines = [
        "VEHICLE DAMAGE COMPARISON",
        "",
        f"Vehicle: {plate} ({ticket.vehicle.make} {ticket.vehicle.model})" if ticket.vehicle else f"Vehicle: {plate}",
        "",
        "ENTRY INSPECTION:",
    ]
    if all_existing:
        for ex in all_existing:
            lines.append(
                f"- Damage: {ex['damage_type'].replace('_', ' ').title()} | "
                f"Vehicle Part: {ex['vehicle_part']} | Location: {ex.get('location', 'Centre')} | "
                f"Confidence: {round(ex['confidence_score']*100, 1)}%"
            )
    else:
        lines.append("No pre-existing damage detected.")

    lines.extend(["", "EXIT INSPECTION:"])
    if all_new:
        for nd in all_new:
            lines.append(f"- Damage: {nd['damage_type'].replace('_', ' ').title()}")
            lines.append(f"- Vehicle Part: {nd['vehicle_part']}")
            lines.append(f"- Location: {nd.get('location', 'Centre')}")
            lines.append(f"- Confidence: {round(nd['confidence_score']*100, 1)}%")
    elif all_uncertain:
        for u in all_uncertain:
            lines.append(f"- Angle {str(u['angle']).upper()}: {u['reason']}")
    else:
        for ev in evidence_pairs:
            lines.append(f"- Angle {ev['angle'].upper()}: {ev['classification']} (SSIM={ev['ssim_score']})")

    lines.extend(["", "COMPARISON RESULT:"])
    if all_new:
        first_nd = all_new[0]
        lines.append(
            f"- New damage: Possible new {first_nd['damage_type'].replace('_', ' ')} "
            f"on {first_nd.get('part_display') or first_nd['vehicle_part']}"
        )
        if len(all_new) > 1:
            lines.append(f"- Additional findings: {len(all_new) - 1} more localized region(s)")
        lines.append("- Evidence: BEFORE and AFTER photographs")
        lines.append("- Status: NEW DAMAGE DETECTED \u2014 Requires employee verification")
    elif all_uncertain:
        lines.append("- New damage: Inconclusive (cannot safely confirm undamaged state)")
        lines.append("- Evidence: BEFORE and AFTER photographs")
        lines.append("- Status: INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED")
    elif all_existing:
        lines.append("- Existing damage: Pre-existing damage preserved unchanged")
        lines.append("- New damage: None detected")
        lines.append("- Evidence: BEFORE and AFTER photographs")
        lines.append("- Status: PRE-EXISTING DAMAGE")
    else:
        lines.append("- New damage: None detected")
        lines.append(f"- Verified clean areas: {', '.join(unchanged_parts) if unchanged_parts else 'All inspected panels'}")
        lines.append("- Evidence: BEFORE and AFTER photographs")
        lines.append("- Status: NO NEW DAMAGE DETECTED")

    report_text = "\n".join(lines)

    entry_insp = db.query(VehicleInspection).filter(
        VehicleInspection.ticket_id == ticket_id, VehicleInspection.inspection_type == "ENTRY"
    ).first()
    exit_insp = db.query(VehicleInspection).filter(
        VehicleInspection.ticket_id == ticket_id, VehicleInspection.inspection_type == "EXIT"
    ).first()
    if exit_insp and exit_insp.status == "in_progress":
        exit_insp.status = "completed"

    comp_report = DamageComparisonReport(
        ticket_id=ticket_id,
        vehicle_id=ticket.vehicle_id,
        entry_inspection_id=entry_insp.id if entry_insp else None,
        exit_inspection_id=exit_insp.id if exit_insp else None,
        overall_status=overall_status,
        existing_damages_json=json.dumps(all_existing),
        new_damages_json=json.dumps(all_new),
        uncertain_items_json=json.dumps(all_uncertain),
        unchanged_parts_json=json.dumps(unchanged_parts),
        evidence_pairs_json=json.dumps(evidence_pairs),
        report_text=report_text,
        created_at=datetime.now(timezone.utc),
    )
    db.add(comp_report)

    if all_new:
        NotificationService.dispatch_security_alert(
            db,
            ticket_id=ticket_id,
            vehicle_id=ticket.vehicle_id,
            alert_type="damage_detected",
            severity="high",
            title=f"POSSIBLE NEW DAMAGE: Vehicle {plate}",
            description=f"Full EXIT comparison flagged {len(all_new)} possible new damage finding(s).",
        )

    db.commit()
    db.refresh(comp_report)
    return _serialize_comparison_report(comp_report)


@router.get("/{ticket_id}/report")
def get_latest_comparison_report(
    ticket_id: int,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Fetch latest automatic DamageComparisonReport for a ticket."""
    rep = (
        db.query(DamageComparisonReport)
        .filter(DamageComparisonReport.ticket_id == ticket_id)
        .order_by(DamageComparisonReport.created_at.desc(), DamageComparisonReport.id.desc())
        .first()
    )
    if not rep:
        return {"has_report": False, "ticket_id": ticket_id}
    return _serialize_comparison_report(rep)


@router.post("/{ticket_id}/confirm-report")
def confirm_comparison_report(
    ticket_id: int,
    payload: Optional[dict] = None,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Employee reviews and confirms the generated before-and-after DamageComparisonReport."""
    rep = (
        db.query(DamageComparisonReport)
        .filter(DamageComparisonReport.ticket_id == ticket_id)
        .order_by(DamageComparisonReport.created_at.desc(), DamageComparisonReport.id.desc())
        .first()
    )
    if not rep:
        raise HTTPException(status_code=404, detail="No damage comparison report generated yet. Run comparison first.")

    user_id = int(current_user["sub"])
    emp_code = _resolve_employee_code(db, current_user)
    now = datetime.now(timezone.utc)
    notes = str((payload or {}).get("notes") or "").strip()

    rep.confirmed_by_user_id = user_id
    rep.confirmed_by_employee_id = emp_code
    rep.confirmed_at = now
    if notes:
        rep.employee_notes = notes

    exit_insp = db.query(VehicleInspection).filter(
        VehicleInspection.ticket_id == ticket_id, VehicleInspection.inspection_type == "EXIT"
    ).first()
    if exit_insp:
        exit_insp.status = "confirmed"
        exit_insp.reviewed_by_user_id = user_id
        exit_insp.reviewed_at = now

    db.commit()
    db.refresh(rep)

    NotificationService.log_activity(
        db,
        action="INSPECTION_REPORT_CONFIRMED",
        activity_type="INSPECTION_REPORT",
        user_id=user_id,
        entity_type="damage_comparison_report",
        entity_id=rep.id,
        details=f"{emp_code} reviewed & confirmed AI Damage Report for ticket #{ticket_id} ({rep.overall_status}).",
    )
    return _serialize_comparison_report(rep)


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
