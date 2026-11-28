from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from app.core.security import require_roles
from app.ai_models.retrieval_prediction.retrieval_prediction import RetrievalPredictor
from app.ai_models.retrieval_prediction.model_training import train_and_evaluate_models

router = APIRouter(prefix="/api/predictions", tags=["AI Predictive Retrieval"])

predictor = RetrievalPredictor()

class PredictionEstimateRequest(BaseModel):
    vehicle_type: str = "Sedan"
    floor_level: str = "Ground"
    slot_distance_meters: float = 45.0
    active_queue_size: int = 2
    staff_experience_retrievals: int = 60
    hour_of_day: int = 17
    is_weekend: bool = False
    parking_duration_hours: float = 3.0

@router.post("/estimate")
def estimate_retrieval_duration(
    payload: PredictionEstimateRequest,
    current_user: dict = Depends(require_roles(["customer", "valet_staff", "admin"]))
):
    """Generates an on-the-fly retrieval duration prediction using Random Forest model."""
    features = payload.dict()
    return predictor.predict_retrieval_time(features)

@router.get("/metrics")
def get_prediction_metrics(current_user: dict = Depends(require_roles(["valet_staff", "admin"]))):
    """
    Returns AI model benchmark performance:
    RandomForestRegressor vs Baseline Linear Regression ($R^2$, MAE, RMSE, Feature Importances).
    """
    return predictor.get_model_evaluation_metrics()

@router.post("/retrain")
def trigger_model_retraining(current_user: dict = Depends(require_roles(["admin"]))):
    """Admin endpoint to re-train the model on fresh historical logs."""
    new_metrics = train_and_evaluate_models()
    predictor._load_models()
    return {
        "message": "AI Predictive Retrieval model retrained and updated successfully.",
        "metrics": new_metrics
    }
