import os
import json
from typing import Dict, Any, Optional, List
import joblib
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from app.ai_models.retrieval_prediction.data_preprocessing import (
    preprocess_features, FEATURE_COLUMNS, VEHICLE_TYPE_MAP, FLOOR_LEVEL_MAP
)

DATASET_PATH = Path("datasets/historical_valet_logs.csv")
MODEL_SAVE_DIR = Path("ai_models/retrieval_prediction")
MODEL_PATH = MODEL_SAVE_DIR / "retrieval_model.joblib"
METRICS_PATH = MODEL_SAVE_DIR / "model_metrics.json"

def generate_synthetic_dataset(num_samples: int = 2500) -> pd.DataFrame:
    """
    Generates a realistic historical dataset modeling valet retrieval dynamics:
    - Distance, floor, staff skill, vehicle type, and queue load impacts.
    """
    np.random.seed(42)

    hours = np.random.randint(8, 24, num_samples)
    is_weekend = np.random.choice([0, 1], size=num_samples, p=[0.7, 0.3])
    vehicle_types = np.random.choice(list(VEHICLE_TYPE_MAP.keys()), size=num_samples, p=[0.45, 0.25, 0.15, 0.10, 0.05])
    floor_levels = np.random.choice(list(FLOOR_LEVEL_MAP.keys()), size=num_samples, p=[0.40, 0.35, 0.20, 0.05])
    
    # Distance: Ground (15-60m), B1 (60-120m), B2 (110-180m), Rooftop (90-150m)
    distances = []
    for fl in floor_levels:
        if fl == "Ground":
            distances.append(np.random.uniform(15, 55))
        elif fl == "Basement 1":
            distances.append(np.random.uniform(60, 115))
        elif fl == "Basement 2":
            distances.append(np.random.uniform(110, 175))
        else:
            distances.append(np.random.uniform(85, 145))
    distances = np.array(distances)

    queue_sizes = np.random.poisson(lam=3.0, size=num_samples)
    staff_experiences = np.random.randint(10, 250, num_samples)
    parking_durations = np.random.exponential(scale=3.5, size=num_samples) + 0.5

    # Target calculation: actual_retrieval_minutes with realistic physical delays & noise
    base_time = 2.0  # Walking to desk, grabbing key, walking to car bay
    distance_delay = distances * 0.035  # ~3.5 min per 100 meters traversal
    floor_delay = np.array([FLOOR_LEVEL_MAP[fl] * 1.4 for fl in floor_levels])
    queue_delay = queue_sizes * 1.15
    rush_hour_factor = np.array([1.5 if (12 <= h <= 14 or 18 <= h <= 21) else 1.0 for h in hours])
    vehicle_caution = np.array([1.3 if vt in ["Luxury", "Sports"] else 1.0 for vt in vehicle_types])
    staff_efficiency = 1.0 - (staff_experiences / 600.0)  # Experienced staff up to 35% faster
    noise = np.random.normal(0, 0.45, num_samples)

    retrieval_minutes = (
        (base_time + distance_delay + floor_delay + queue_delay) *
        rush_hour_factor * vehicle_caution * staff_efficiency + noise
    )
    # Clip between 2.0 and 25.0 minutes
    retrieval_minutes = np.clip(retrieval_minutes, 2.0, 25.0)

    df = pd.DataFrame({
        "hour_of_day": hours,
        "is_weekend": is_weekend,
        "vehicle_type": vehicle_types,
        "floor_level": floor_levels,
        "slot_distance_meters": np.round(distances, 1),
        "active_queue_size": queue_sizes,
        "staff_experience_retrievals": staff_experiences,
        "parking_duration_hours": np.round(parking_durations, 2),
        "actual_retrieval_minutes": np.round(retrieval_minutes, 2)
    })

    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATASET_PATH, index=False)
    print(f"[DATASET] Generated synthetic historical training dataset: {DATASET_PATH} ({len(df)} records)")
    return df

def train_and_evaluate_models() -> Dict[str, Any]:
    """
    Trains Random Forest Regressor and baseline Linear Regression,
    saves artifacts, and returns comparative metrics.
    """
    if not DATASET_PATH.exists():
        df = generate_synthetic_dataset()
    else:
        df = pd.read_csv(DATASET_PATH)

    X = preprocess_features(df)
    y = df["actual_retrieval_minutes"]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    # 1. Baseline Model: Linear Regression
    baseline_model = LinearRegression()
    baseline_model.fit(X_train, y_train)
    baseline_preds = baseline_model.predict(X_test)
    baseline_mae = mean_absolute_error(y_test, baseline_preds)
    baseline_rmse = np.sqrt(mean_squared_error(y_test, baseline_preds))
    baseline_r2 = r2_score(y_test, baseline_preds)

    # 2. Production Model: Random Forest Regressor
    rf_model = RandomForestRegressor(n_estimators=120, max_depth=12, random_state=42)
    rf_model.fit(X_train, y_train)
    rf_preds = rf_model.predict(X_test)
    rf_mae = mean_absolute_error(y_test, rf_preds)
    rf_rmse = np.sqrt(mean_squared_error(y_test, rf_preds))
    rf_r2 = r2_score(y_test, rf_preds)

    # Feature Importance
    feature_importances = dict(zip(FEATURE_COLUMNS, [round(float(imp), 4) for imp in rf_model.feature_importances_]))

    metrics = {
        "dataset_size": len(df),
        "train_size": len(X_train),
        "test_size": len(X_test),
        "baseline_model": {
            "name": "LinearRegression",
            "mae": round(float(baseline_mae), 3),
            "rmse": round(float(baseline_rmse), 3),
            "r2_score": round(float(baseline_r2), 3)
        },
        "production_model": {
            "name": "RandomForestRegressor",
            "mae": round(float(rf_mae), 3),
            "rmse": round(float(rf_rmse), 3),
            "r2_score": round(float(rf_r2), 3),
            "improvement_pct_over_baseline": round(((baseline_mae - rf_mae) / baseline_mae) * 100, 2)
        },
        "feature_importances": feature_importances
    }

    MODEL_SAVE_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(rf_model, MODEL_PATH)
    joblib.dump(baseline_model, MODEL_SAVE_DIR / "baseline_model.joblib")

    with open(METRICS_PATH, "w") as f:
        json.dump(metrics, f, indent=2)

    print(f"[AI RETRIEVAL] Random Forest Model trained successfully!")
    print(f" -> RF MAE: {rf_mae:.3f} mins | Baseline MAE: {baseline_mae:.3f} mins")
    print(f" -> RF R2 Score: {rf_r2:.3f} | Artifact: {MODEL_PATH}")

    return metrics

if __name__ == "__main__":
    train_and_evaluate_models()
