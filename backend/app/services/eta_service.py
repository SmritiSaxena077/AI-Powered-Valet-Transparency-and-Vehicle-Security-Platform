import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.models import RetrievalRequest, ValetStaff, ValetTicket
from app.ai_models.retrieval_prediction.retrieval_prediction import RetrievalPredictor

_predictor = RetrievalPredictor()


def estimate_retrieval_eta(db: Session, ticket: ValetTicket) -> Dict[str, Any]:
    """
    Computes dynamic vehicle retrieval ETA (in approximate minutes) from:
    1. Active retrieval queue depth ahead of ticket
    2. Currently active valet staff count
    3. Slot distance from exit gate & floor level
    4. Historical delivered retrieval times + Random Forest regressor blend
    """
    active_queue = (
        db.query(RetrievalRequest)
        .filter(RetrievalRequest.status.in_(["queued", "locating", "assigned", "preparing", "fetching", "on_the_way"]))
        .count()
    )
    active_staff_count = max(
        1,
        db.query(ValetStaff).filter(ValetStaff.shift_status == "active").count(),
    )

    slot_dist = float(ticket.parking_slot.distance_meters) if ticket.parking_slot else 45.0
    floor_level = ticket.parking_slot.floor_level if ticket.parking_slot else "Ground"

    checkin_t = ticket.check_in_time or ticket.created_at or datetime.now(timezone.utc)
    if checkin_t.tzinfo is None:
        checkin_t = checkin_t.replace(tzinfo=timezone.utc)
    parking_duration_hrs = max(0.1, (datetime.now(timezone.utc) - checkin_t).total_seconds() / 3600.0)

    # Historical observed average
    hist_avg = db.query(func.avg(RetrievalRequest.actual_retrieval_mins)).filter(
        RetrievalRequest.status == "delivered",
        RetrievalRequest.actual_retrieval_mins != None,
    ).scalar()

    now_local = datetime.now()
    features = {
        "hour_of_day": now_local.hour,
        "is_weekend": now_local.weekday() >= 5,
        "vehicle_type": ticket.vehicle.vehicle_type if ticket.vehicle else "Sedan",
        "slot_distance_meters": slot_dist,
        "floor_level": floor_level,
        "active_queue_size": active_queue,
        "staff_experience_retrievals": 50,
        "parking_duration_hours": round(parking_duration_hrs, 2),
    }

    ml_pred = _predictor.predict_retrieval_time(features)
    ml_mins = float(ml_pred["predicted_duration_minutes"])

    # Physical queue + walk/drive factor
    queue_wait = (max(0, active_queue - 1) / active_staff_count) * 2.5
    floor_penalty = 1.5 if "basement" in floor_level.lower() else 0.5
    walk_drive_mins = (slot_dist / 30.0) + floor_penalty

    if hist_avg is not None:
        blended = (0.45 * ml_mins) + (0.35 * (walk_drive_mins + queue_wait)) + (0.20 * float(hist_avg))
    else:
        blended = (0.60 * ml_mins) + (0.40 * (walk_drive_mins + queue_wait))

    eta_mins = round(max(2.0, min(30.0, blended)), 1)
    return {
        "estimated_mins": eta_mins,
        "active_queue": active_queue,
        "active_staff": active_staff_count,
        "baseline_mins": ml_pred["baseline_duration_minutes"],
        "priority_recommendation": ml_pred["priority_recommendation"],
        "model_version": ml_pred["model_version"],
    }
