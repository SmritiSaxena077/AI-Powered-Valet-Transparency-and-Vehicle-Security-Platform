from typing import Dict, Any, List, Optional
from datetime import datetime
from app.ai_models.joyride_detection.geofencing import GeofenceManager
from app.core.config import settings

class JoyrideAnomalyDetector:
    """
    Evaluates real-time or simulated GPS telemetry to protect parked vehicles
    from unauthorized excursions, joyrides, and dangerous driving behaviors.
    """

    def __init__(
        self,
        geofence_manager: Optional[GeofenceManager] = None,
        speed_limit_kmh: float = 35.0,
        max_allowed_acceleration_kmh_s: float = 15.0
    ):
        self.geofence = geofence_manager or GeofenceManager(
            center_lat=settings.GEOFENCE_CENTER_LAT,
            center_lng=settings.GEOFENCE_CENTER_LNG,
            radius_meters=settings.GEOFENCE_RADIUS_METERS
        )
        self.speed_limit_kmh = speed_limit_kmh
        self.max_acceleration = max_allowed_acceleration_kmh_s

    def evaluate_telemetry(
        self,
        lat: float,
        lng: float,
        speed_kmh: float,
        prev_speed_kmh: Optional[float] = None,
        time_delta_seconds: float = 1.0,
        vehicle_plate: str = "VEHICLE"
    ) -> Dict[str, Any]:
        """
        Analyzes a single GPS telemetry event against safety baselines.
        Returns evaluation result with flagged anomalies and security alert details if breached.
        """
        is_inside, distance_from_hub = self.geofence.is_within_geofence(lat, lng)
        reasons = []
        alerts_to_generate = []
        is_joyride_risk = False
        risk_level = "LOW"

        # 1. Check Geofence Breach
        if not is_inside:
            is_joyride_risk = True
            risk_level = "CRITICAL"
            breach_distance = round(distance_from_hub - self.geofence.radius_meters, 1)
            reasons.append(f"Perimeter breached: Vehicle is {breach_distance}m outside authorized geofence radius.")
            alerts_to_generate.append({
                "alert_type": "geofence_breach",
                "severity": "critical",
                "title": f"GEOFENCE BREACH: Vehicle {vehicle_plate} Outside Authorized Zone",
                "description": (
                    f"Vehicle {vehicle_plate} has exited the valet perimeter. "
                    f"Current distance from facility center is {round(distance_from_hub, 1)}m "
                    f"(Permitted limit: {self.geofence.radius_meters}m). Immediate attention required."
                )
            })

        # 2. Check Speed Violation
        if speed_kmh > self.speed_limit_kmh:
            is_joyride_risk = True
            if risk_level != "CRITICAL":
                risk_level = "HIGH"
            overspeed_amt = round(speed_kmh - self.speed_limit_kmh, 1)
            reasons.append(f"Excessive speed detected: {speed_kmh} km/h (Limit: {self.speed_limit_kmh} km/h, +{overspeed_amt} km/h).")
            alerts_to_generate.append({
                "alert_type": "speed_violation",
                "severity": "high" if speed_kmh > (self.speed_limit_kmh + 20) else "medium",
                "title": f"SPEED VIOLATION: Vehicle {vehicle_plate} Speeding in Valet Zone",
                "description": (
                    f"Vehicle {vehicle_plate} recorded traveling at {speed_kmh} km/h, "
                    f"exceeding the valet facility safety limit of {self.speed_limit_kmh} km/h."
                )
            })

        # 3. Check Acceleration Spike (Telemetry Anomaly)
        if prev_speed_kmh is not None and time_delta_seconds > 0:
            acceleration = (speed_kmh - prev_speed_kmh) / time_delta_seconds
            if acceleration > self.max_acceleration:
                is_joyride_risk = True
                if risk_level == "LOW":
                    risk_level = "MEDIUM"
                reasons.append(f"Harsh acceleration detected: +{round(acceleration, 1)} km/h per second.")
                alerts_to_generate.append({
                    "alert_type": "joyride_deviation",
                    "severity": "medium",
                    "title": f"AGGRESSIVE DRIVING: Sudden Acceleration on {vehicle_plate}",
                    "description": (
                        f"Rapid acceleration spike of {round(acceleration, 1)} km/h/s registered on vehicle {vehicle_plate}. "
                        "Indicates possible reckless driving or unauthorized test-revving."
                    )
                })

        return {
            "is_joyride_risk": is_joyride_risk,
            "geofence_breach": not is_inside,
            "speed_violation": speed_kmh > self.speed_limit_kmh,
            "current_speed_kmh": round(speed_kmh, 1),
            "speed_limit_kmh": self.speed_limit_kmh,
            "distance_from_center_meters": round(distance_from_hub, 1),
            "geofence_radius_meters": self.geofence.radius_meters,
            "risk_level": risk_level,
            "reasons": reasons,
            "generated_alerts": alerts_to_generate
        }
