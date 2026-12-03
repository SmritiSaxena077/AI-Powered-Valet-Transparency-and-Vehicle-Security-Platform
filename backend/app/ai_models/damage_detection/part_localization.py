import os
from typing import Dict, Any, List, Optional, Tuple
import numpy as np

STANDARD_VEHICLE_PARTS = (
    "Front bumper",
    "Rear bumper",
    "Left front door",
    "Left rear door",
    "Right front door",
    "Right rear door",
    "Bonnet",
    "Roof",
    "Windshield",
    "Rear windshield",
    "Left mirror",
    "Right mirror",
    "Front-left wheel",
    "Front-right wheel",
    "Rear-left wheel",
    "Rear-right wheel",
)

PART_CLASS_ALIASES = {
    "front_bumper": "Front bumper",
    "rear_bumper": "Rear bumper",
    "back_bumper": "Rear bumper",
    "left_front_door": "Left front door",
    "front_left_door": "Left front door",
    "left_rear_door": "Left rear door",
    "rear_left_door": "Left rear door",
    "right_front_door": "Right front door",
    "front_right_door": "Right front door",
    "right_rear_door": "Right rear door",
    "rear_right_door": "Right rear door",
    "bonnet": "Bonnet",
    "hood": "Bonnet",
    "roof": "Roof",
    "windshield": "Windshield",
    "front_windshield": "Windshield",
    "rear_windshield": "Rear windshield",
    "back_glass": "Rear windshield",
    "left_mirror": "Left mirror",
    "right_mirror": "Right mirror",
    "front_left_wheel": "Front-left wheel",
    "front_right_wheel": "Front-right wheel",
    "rear_left_wheel": "Rear-left wheel",
    "rear_right_wheel": "Rear-right wheel",
}


class VehiclePartLocalizer:
    """
    Phase 3: Maps every detected damage region to one of the 16 standardized vehicle parts.
    Uses a trained YOLOv8 car-part detector/segmenter (`parts_best.pt`) when available,
    falling back to perspective-aware spatial region mapping conditioned on camera angle
    and damage class cues.
    """

    def __init__(self, part_weights_path: str = "ai_models/damage_detection/weights/parts_best.pt"):
        self.part_weights_path = part_weights_path
        self.parts_model = None
        self.is_parts_yolo_loaded = False
        if os.path.exists(part_weights_path):
            try:
                from ultralytics import YOLO
                self.parts_model = YOLO(part_weights_path)
                self.is_parts_yolo_loaded = True
                print(f"[AI PART] Loaded YOLOv8 part segmentation model from {part_weights_path}")
            except Exception as exc:
                print(f"[AI PART NOTICE] Unable to load part weights ({exc}); using perspective geometry mapper.")

    @staticmethod
    def normalize_part_name(raw: str) -> str:
        clean = (raw or "").strip().lower().replace(" ", "_").replace("-", "_")
        return PART_CLASS_ALIASES.get(clean, raw.strip() if raw in STANDARD_VEHICLE_PARTS else "Front bumper")

    def detect_parts_yolo(self, image: np.ndarray) -> List[Dict[str, Any]]:
        if not self.is_parts_yolo_loaded or self.parts_model is None:
            return []
        try:
            results = self.parts_model.predict(image, conf=0.25, verbose=False)
            detected = []
            for r in results:
                for box in r.boxes:
                    b = box.xyxy[0].cpu().numpy().astype(int)
                    cls_id = int(box.cls[0].cpu().numpy())
                    conf = float(box.conf[0].cpu().numpy())
                    raw_name = self.parts_model.names.get(cls_id, "Front bumper")
                    detected.append({
                        "vehicle_part": self.normalize_part_name(str(raw_name)),
                        "confidence": conf,
                        "bbox": {"x": int(b[0]), "y": int(b[1]), "w": int(b[2] - b[0]), "h": int(b[3] - b[1])},
                    })
            return detected
        except Exception:
            return []

    @staticmethod
    def _box_iou(a: Dict[str, int], b: Dict[str, int]) -> float:
        ix1 = max(a["x"], b["x"])
        iy1 = max(a["y"], b["y"])
        ix2 = min(a["x"] + a["w"], b["x"] + b["w"])
        iy2 = min(a["y"] + a["h"], b["y"] + b["h"])
        if ix1 >= ix2 or iy1 >= iy2:
            return 0.0
        inter = (ix2 - ix1) * (iy2 - iy1)
        union = (a["w"] * a["h"]) + (b["w"] * b["h"]) - inter
        return float(inter) / float(union) if union > 0 else 0.0

    def _map_by_geometry(
        self,
        bbox: Dict[str, int],
        coords: Dict[str, float],
        angle: str,
        damage_type: str,
    ) -> Tuple[str, float]:
        cx = float(coords.get("x_center", 0.5))
        cy = float(coords.get("y_center", 0.5))
        ang = (angle or "front").strip().lower()
        dtype = (damage_type or "").strip().lower()

        if ang == "front":
            if dtype in ("wheel_damage", "tire_flat") and cy > 0.58:
                return ("Front-left wheel" if cx < 0.5 else "Front-right wheel"), 0.80
            if dtype == "broken_headlight":
                return "Front bumper", 0.85
            if cy < 0.22:
                return "Roof", 0.78
            if cy < 0.45:
                return "Windshield", 0.84
            if cy < 0.65:
                if cx < 0.16:
                    return "Left mirror", 0.75
                if cx > 0.84:
                    return "Right mirror", 0.75
                return "Bonnet", 0.85
            return "Front bumper", 0.88

        if ang == "rear":
            if dtype in ("wheel_damage", "tire_flat") and cy > 0.58:
                return ("Rear-left wheel" if cx < 0.5 else "Rear-right wheel"), 0.80
            if dtype == "broken_taillight":
                return "Rear bumper", 0.84
            if cy < 0.22:
                return "Roof", 0.78
            if cy < 0.48:
                return "Rear windshield", 0.84
            return "Rear bumper", 0.87

        if ang == "left":
            if dtype == "damaged_mirror" or (0.28 <= cy <= 0.48 and 0.22 <= cx <= 0.42):
                return ("Left mirror" if dtype == "damaged_mirror" else ("Left front door" if cx < 0.52 else "Left rear door")), 0.81
            if cy < 0.24:
                return "Roof", 0.80
            if cy > 0.62:
                if cx < 0.36:
                    return "Front-left wheel", 0.84
                if cx > 0.64:
                    return "Rear-left wheel", 0.84
            if cx < 0.22:
                return ("Front bumper" if cy > 0.55 else "Bonnet"), 0.79
            if cx > 0.80:
                return "Rear bumper", 0.79
            return ("Left front door" if cx <= 0.52 else "Left rear door"), 0.84

        if ang == "right":
            if dtype == "damaged_mirror" or (0.28 <= cy <= 0.48 and 0.58 <= cx <= 0.78):
                return ("Right mirror" if dtype == "damaged_mirror" else ("Right front door" if cx >= 0.48 else "Right rear door")), 0.81
            if cy < 0.24:
                return "Roof", 0.80
            if cy > 0.62:
                if cx > 0.64:
                    return "Front-right wheel", 0.84
                if cx < 0.36:
                    return "Rear-right wheel", 0.84
            if cx > 0.78:
                return ("Front bumper" if cy > 0.55 else "Bonnet"), 0.79
            if cx < 0.20:
                return "Rear bumper", 0.79
            return ("Right front door" if cx >= 0.48 else "Right rear door"), 0.84

        if ang == "bonnet_windshield":
            if cy < 0.18:
                return "Roof", 0.80
            if cy < 0.50:
                return "Windshield", 0.88
            if cy > 0.85:
                return "Front bumper", 0.76
            return "Bonnet", 0.88

        if ang == "wheels_tyres":
            if cx < 0.5 and cy <= 0.5:
                return "Front-left wheel", 0.78
            if cx >= 0.5 and cy <= 0.5:
                return "Front-right wheel", 0.78
            if cx < 0.5:
                return "Rear-left wheel", 0.78
            return "Rear-right wheel", 0.78

        # Extra close-up / damage angle fallback cues
        if dtype == "broken_headlight":
            return "Front bumper", 0.75
        if dtype == "broken_taillight":
            return "Rear bumper", 0.75
        if dtype == "damaged_mirror":
            return ("Left mirror" if cx < 0.5 else "Right mirror"), 0.74
        if dtype == "wheel_damage":
            return ("Front-left wheel" if cx < 0.5 else "Front-right wheel"), 0.74
        return ("Windshield" if (dtype == "crack" and cy < 0.45) else ("Bonnet" if cy < 0.6 else "Front bumper")), 0.66

    @staticmethod
    def _compute_sub_location(part_name: str, coords: Dict[str, float]) -> Tuple[str, str]:
        """Returns granular sub-location (e.g. 'Left side', 'Centre', 'Right side') & readable label."""
        cx = float(coords.get("x_center", 0.5))
        cy = float(coords.get("y_center", 0.5))
        horiz = "Left side" if cx < 0.38 else ("Right side" if cx > 0.62 else "Centre")
        vert = "Upper" if cy < 0.42 else ("Lower" if cy > 0.68 else "Mid")

        display_aliases = {
            "Front-left wheel": "Left front tyre",
            "Front-right wheel": "Right front tyre",
            "Rear-left wheel": "Left rear tyre",
            "Rear-right wheel": "Right rear tyre",
            "Left front door": "Front left door",
            "Right front door": "Front right door",
            "Left rear door": "Rear left door",
            "Right rear door": "Rear right door",
        }
        base_disp = display_aliases.get(part_name, part_name)

        if "bumper" in part_name.lower() or "bonnet" in part_name.lower() or "windshield" in part_name.lower() or "roof" in part_name.lower():
            return horiz, f"{base_disp} \u2013 {horiz}"
        if "door" in part_name.lower():
            loc = f"{vert} {horiz.lower()}"
            return loc, f"{base_disp} \u2013 {loc}"
        return horiz, base_disp

    def localize_damages(
        self,
        image: np.ndarray,
        damages: List[Dict[str, Any]],
        angle: str = "front",
    ) -> List[Dict[str, Any]]:
        """Enriches each damage dictionary with `vehicle_part`, `location`, `part_display`, `part_confidence`, and method."""
        part_boxes = self.detect_parts_yolo(image)
        for dmg in damages:
            bbox = dmg["bounding_box"]
            coords = dmg.get("damage_coordinates", {})
            best_part = None
            best_score = 0.0

            if part_boxes:
                for pb in part_boxes:
                    iou = self._box_iou(bbox, pb["bbox"])
                    if iou > best_score:
                        best_score = iou
                        best_part = pb

            if not (dmg.get("vehicle_part") in STANDARD_VEHICLE_PARTS and dmg.get("part_confidence") is not None):
                if best_part is not None and best_score >= 0.15:
                    dmg["vehicle_part"] = best_part["vehicle_part"]
                    dmg["part_confidence"] = round(float(best_part["confidence"]), 3)
                    dmg["part_localization_method"] = "YOLO_PART_SEG"
                else:
                    part_name, p_conf = self._map_by_geometry(
                        bbox=bbox,
                        coords=coords,
                        angle=angle,
                        damage_type=str(dmg.get("damage_type", "")),
                    )
                    dmg["vehicle_part"] = part_name
                    dmg["part_confidence"] = round(p_conf, 3)
                    dmg["part_localization_method"] = "PERSPECTIVE_PART_MAP"

            loc, disp = self._compute_sub_location(str(dmg["vehicle_part"]), coords)
            dmg["location"] = loc
            dmg["part_display"] = disp
        return damages
