import math
from typing import Tuple, List, Dict, Any

class GeofenceManager:
    """
    Manages geographical boundaries for the valet facility:
    - Haversine great-circle distance calculation
    - Circular radius validation
    - Arbitrary polygon geofence ray-casting point-in-polygon verification
    """

    def __init__(
        self,
        center_lat: float = 37.7749,
        center_lng: float = -122.4194,
        radius_meters: float = 400.0
    ):
        self.center_lat = center_lat
        self.center_lng = center_lng
        self.radius_meters = radius_meters
        # Define permitted valet facility boundary polygon (valet parking corridors and lots)
        self.facility_polygon: List[Tuple[float, float]] = [
            (center_lat + 0.0035, center_lng - 0.0035),
            (center_lat + 0.0035, center_lng + 0.0035),
            (center_lat - 0.0035, center_lng + 0.0035),
            (center_lat - 0.0035, center_lng - 0.0035),
        ]

    @staticmethod
    def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculates great circle distance between two points in meters using Haversine formula.
        """
        R = 6371000.0  # Earth's radius in meters
        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        delta_phi = math.radians(lat2 - lat1)
        delta_lambda = math.radians(lon2 - lon1)

        a = (math.sin(delta_phi / 2.0) ** 2 +
             math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2)
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
        return R * c

    def is_within_geofence(self, lat: float, lng: float) -> Tuple[bool, float]:
        """
        Returns:
            - is_inside: True if coordinates fall within authorized radius
            - distance_from_center: Current distance in meters
        """
        distance = self.haversine_distance(self.center_lat, self.center_lng, lat, lng)
        is_inside = distance <= self.radius_meters
        return is_inside, distance

    def is_within_polygon(self, lat: float, lng: float) -> bool:
        """
        Ray-casting algorithm for checking if point is inside arbitrary polygon.
        """
        poly = self.facility_polygon
        n = len(poly)
        inside = False
        p1x, p1y = poly[0]
        for i in range(n + 1):
            p2x, p2y = poly[i % n]
            if lat > min(p1x, p2x):
                if lat <= max(p1x, p2x):
                    if lng <= max(p1y, p2y):
                        if p1x != p2x:
                            xinters = (lat - p1x) * (p2y - p1y) / (p2x - p1x) + p1y
                        if p1y == p2y or lng <= xinters:
                            inside = not inside
            p1x, p1y = p2x, p2y
        return inside

    def get_geofence_details(self) -> Dict[str, Any]:
        """Returns geofence configuration for map rendering."""
        return {
            "center": {"lat": self.center_lat, "lng": self.center_lng},
            "radius_meters": self.radius_meters,
            "polygon": [{"lat": p[0], "lng": p[1]} for p in self.facility_polygon]
        }
