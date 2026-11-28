import pandas as pd
import numpy as np
from typing import Tuple, Dict, Any

VEHICLE_TYPE_MAP = {"Sedan": 0, "SUV": 1, "Luxury": 2, "Electric": 3, "Sports": 4}
FLOOR_LEVEL_MAP = {"Ground": 0, "Basement 1": 1, "Basement 2": 2, "Rooftop": 3}

FEATURE_COLUMNS = [
    "hour_of_day",
    "is_weekend",
    "vehicle_type_code",
    "slot_distance_meters",
    "floor_level_code",
    "active_queue_size",
    "staff_experience_retrievals",
    "parking_duration_hours"
]

def preprocess_features(df: pd.DataFrame) -> pd.DataFrame:
    """Preprocesses raw dataframe into structured feature matrix for training or inference."""
    data = df.copy()

    # Map categorical features with fallbacks
    data["vehicle_type_code"] = data["vehicle_type"].map(VEHICLE_TYPE_MAP).fillna(0).astype(int)
    data["floor_level_code"] = data["floor_level"].map(FLOOR_LEVEL_MAP).fillna(0).astype(int)
    data["is_weekend"] = data["is_weekend"].astype(int)
    data["hour_of_day"] = data["hour_of_day"].astype(int)
    data["slot_distance_meters"] = data["slot_distance_meters"].astype(float)
    data["active_queue_size"] = data["active_queue_size"].astype(int)
    data["staff_experience_retrievals"] = data["staff_experience_retrievals"].astype(int)
    data["parking_duration_hours"] = data["parking_duration_hours"].astype(float)

    return data[FEATURE_COLUMNS]

def prepare_single_sample(features: Dict[str, Any]) -> pd.DataFrame:
    """Formats a single dictionary of raw features into a model-ready dataframe row."""
    row = {
        "hour_of_day": features.get("hour_of_day", 17),
        "is_weekend": 1 if features.get("is_weekend", False) else 0,
        "vehicle_type": features.get("vehicle_type", "Sedan"),
        "slot_distance_meters": features.get("slot_distance_meters", 45.0),
        "floor_level": features.get("floor_level", "Ground"),
        "active_queue_size": features.get("active_queue_size", 2),
        "staff_experience_retrievals": features.get("staff_experience_retrievals", 50),
        "parking_duration_hours": features.get("parking_duration_hours", 2.5)
    }
    df = pd.DataFrame([row])
    return preprocess_features(df)
