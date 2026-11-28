import time
import math
from typing import List, Dict, Any, Optional
from datetime import datetime
from app.ai_models.joyride_detection.geofencing import GeofenceManager
from app.ai_models.joyride_detection.joyride_detection import JoyrideAnomalyDetector
from app.core.config import settings

class GpsSimulator:
    """
    Simulates high-fidelity vehicle telemetry routes for demonstration and testing.
    Explicitly tags all generated data with `is_simulated = True`.
    """

    def __init__(self, center_lat: float = settings.GEOFENCE_CENTER_LAT, center_lng: float = settings.GEOFENCE_CENTER_LNG):
        self.center_lat = center_lat
        self.center_lng = center_lng

    def generate_route(self, scenario: str = "normal") -> List[Dict[str, Any]]:
        """
        Generates realistic GPS breadcrumbs based on scenario:
        - 'normal': Safe parking within the valet facility (0 to 18 km/h, well inside geofence)
        - 'joyride': Unauthorized excursion leaving the perimeter with high speed (> 55 km/h)
        """
        waypoints = []

        if scenario.lower() == "normal":
            # Normal parking sequence from drop-off portico to underground bay A-104
            steps = [
                {"lat_offset": 0.0001, "lng_offset": 0.0001, "speed": 12.0, "heading": 40.0},
                {"lat_offset": 0.0003, "lng_offset": 0.0002, "speed": 15.5, "heading": 45.0},
                {"lat_offset": 0.0005, "lng_offset": 0.0004, "speed": 10.0, "heading": 60.0},
                {"lat_offset": 0.0006, "lng_offset": 0.0005, "speed": 6.0, "heading": 75.0},
                {"lat_offset": 0.0007, "lng_offset": 0.0006, "speed": 2.0, "heading": 90.0},
                {"lat_offset": 0.00075, "lng_offset": 0.00065, "speed": 0.0, "heading": 90.0},
            ]
        else:
            # Joyride scenario: breaches 400m geofence radius out into public expressways
            steps = [
                {"lat_offset": 0.0002, "lng_offset": 0.0002, "speed": 14.0, "heading": 40.0},
                {"lat_offset": 0.0008, "lng_offset": 0.0007, "speed": 32.0, "heading": 45.0},
                {"lat_offset": 0.0018, "lng_offset": 0.0016, "speed": 48.0, "heading": 50.0},  # Approaching boundary
                {"lat_offset": 0.0035, "lng_offset": 0.0032, "speed": 62.0, "heading": 55.0},  # BREACHING GEOFENCE (~500m away)
                {"lat_offset": 0.0055, "lng_offset": 0.0048, "speed": 74.0, "heading": 60.0},  # HIGHWAY JOYRIDE (~800m away)
                {"lat_offset": 0.0070, "lng_offset": 0.0062, "speed": 58.0, "heading": 70.0},  # FAR OUT
            ]

        detector = JoyrideAnomalyDetector()
        prev_speed = 0.0

        for idx, s in enumerate(steps):
            lat = self.center_lat + s["lat_offset"]
            lng = self.center_lng + s["lng_offset"]
            speed = s["speed"]

            eval_res = detector.evaluate_telemetry(
                lat=lat,
                lng=lng,
                speed_kmh=speed,
                prev_speed_kmh=prev_speed,
                time_delta_seconds=2.0
            )

            waypoints.append({
                "step_index": idx + 1,
                "latitude": round(lat, 6),
                "longitude": round(lng, 6),
                "speed_kmh": speed,
                "heading": s["heading"],
                "is_in_geofence": not eval_res["geofence_breach"],
                "is_simulated": True,
                "risk_assessment": eval_res,
                "timestamp": datetime.utcnow().isoformat()
            })
            prev_speed = speed

        return waypoints
