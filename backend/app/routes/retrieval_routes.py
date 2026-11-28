from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import RetrievalRequest, ValetTicket, ValetStaff, PredictionResult
from app.schemas.schemas import RetrievalRequestCreate, RetrievalRequestOut
from app.core.security import require_roles
from app.ai_models.retrieval_prediction.retrieval_prediction import RetrievalPredictor
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/retrieval", tags=["Vehicle Retrieval Queue"])

predictor = RetrievalPredictor()

@router.post("/request", response_model=RetrievalRequestOut, status_code=status.HTTP_201_CREATED)
def request_vehicle_retrieval(
    payload: RetrievalRequestCreate,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Customer initiates vehicle retrieval.
    Triggers AI regression model to estimate arrival duration and sets queue priority.
    """
    ticket = db.query(ValetTicket).filter(ValetTicket.id == payload.ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    if ticket.status == "completed":
        raise HTTPException(status_code=400, detail="This ticket has already been completed.")

    # Check if existing request already queued
    existing_req = db.query(RetrievalRequest).filter(RetrievalRequest.ticket_id == ticket.id).first()
    if existing_req:
        return existing_req

    # Prepare features for ML prediction
    active_queue = db.query(RetrievalRequest).filter(
        RetrievalRequest.status.in_(["queued", "assigned", "fetching"])
    ).count()

    slot_dist = ticket.parking_slot.distance_meters if ticket.parking_slot else 45.0
    floor_level = ticket.parking_slot.floor_level if ticket.parking_slot else "Ground"
    
    # Calculate parking duration
    checkin_t = ticket.check_in_time or ticket.created_at
    parking_duration_hrs = max(0.2, (datetime.now(timezone.utc) - checkin_t.replace(tzinfo=timezone.utc)).total_seconds() / 3600.0)

    features = {
        "hour_of_day": datetime.now().hour,
        "is_weekend": datetime.now().weekday() >= 5,
        "vehicle_type": ticket.vehicle.vehicle_type,
        "slot_distance_meters": slot_dist,
        "floor_level": floor_level,
        "active_queue_size": active_queue,
        "staff_experience_retrievals": 75,
        "parking_duration_hours": round(parking_duration_hrs, 2)
    }

    # Run AI prediction
    pred_result = predictor.predict_retrieval_time(features)

    # Update ticket status
    ticket.status = "retrieval_requested"
    ticket.retrieval_requested_time = datetime.now(timezone.utc)
    ticket.estimated_wait_time_mins = pred_result["predicted_duration_minutes"]

    # Create Retrieval Request Record
    retrieval_req = RetrievalRequest(
        ticket_id=ticket.id,
        customer_id=ticket.customer_id,
        requested_at=datetime.now(timezone.utc),
        estimated_retrieval_mins=pred_result["predicted_duration_minutes"],
        priority_score=pred_result["priority_score"],
        priority_level=pred_result["priority_recommendation"],
        status="queued",
        customer_notes=payload.customer_notes
    )
    db.add(retrieval_req)

    # Save ML Prediction log
    pred_log = PredictionResult(
        ticket_id=ticket.id,
        predicted_duration_minutes=pred_result["predicted_duration_minutes"],
        baseline_duration_minutes=pred_result["baseline_duration_minutes"],
        mae_margin=1.1,
        confidence_score=0.92,
        priority_recommendation=pred_result["priority_recommendation"],
        model_version=pred_result["model_version"]
    )
    db.add(pred_log)

    db.commit()
    db.refresh(retrieval_req)

    NotificationService.log_activity(
        db,
        action="RETRIEVAL_DISPATCH_QUEUED",
        user_id=int(current_user["sub"]),
        entity_type="retrieval_request",
        entity_id=retrieval_req.id,
        details=f"Retrieval queued for vehicle {ticket.vehicle.license_plate}. Estimated arrival: {pred_result['predicted_duration_minutes']} min ({pred_result['priority_recommendation']} Priority)."
    )

    return retrieval_req

@router.get("/queue", response_model=List[RetrievalRequestOut])
def get_retrieval_queue(
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Returns active retrieval queue sorted by smart AI priority score and wait time.
    """
    return db.query(RetrievalRequest).filter(
        RetrievalRequest.status.in_(["queued", "assigned", "fetching", "ready"])
    ).order_by(
        RetrievalRequest.priority_score.desc(),
        RetrievalRequest.requested_at.asc()
    ).all()

@router.put("/{request_id}/status")
def update_retrieval_status(
    request_id: int,
    new_status: str,  # assigned, fetching, ready, delivered
    staff_id: Optional[int] = None,
    current_user: dict = Depends(require_roles(["valet_staff", "admin"])),
    db: Session = Depends(get_db)
):
    """Updates vehicle retrieval stage as valet attendant fetches and delivers the vehicle."""
    req = db.query(RetrievalRequest).filter(RetrievalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Retrieval request not found.")

    target = new_status.lower()
    req.status = target
    if staff_id:
        req.assigned_staff_id = staff_id

    # Sync with ticket
    ticket = req.ticket
    if target == "fetching":
        ticket.status = "in_retrieval"
    elif target == "ready":
        ticket.status = "ready_for_pickup"
    elif target == "delivered":
        ticket.status = "completed"
        ticket.check_out_time = datetime.now(timezone.utc)
        if ticket.parking_slot:
            ticket.parking_slot.status = "available"
        # Record actual retrieval minutes
        req_time = req.requested_at.replace(tzinfo=timezone.utc)
        req.actual_retrieval_mins = round((datetime.now(timezone.utc) - req_time).total_seconds() / 60.0, 1)

    db.commit()
    return {"message": f"Retrieval status updated to {target}.", "status": target}
