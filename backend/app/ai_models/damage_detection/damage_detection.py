import os
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

import cv2
import numpy as np

from app.ai_models.damage_detection.part_localization import VehiclePartLocalizer

STANDARD_DAMAGE_CATEGORIES = (
    "scratch",
    "dent",
    "crack",
    "paint_damage",
    "broken_headlight",
    "broken_taillight",
    "bumper_damage",
    "damaged_mirror",
    "wheel_damage",
)

DAMAGE_CLASS_ALIASES = {
    "scratch": "scratch",
    "scratches": "scratch",
    "surface_scratch": "scratch",
    "scrape": "scratch",
    "dent": "dent",
    "dents": "dent",
    "ding": "dent",
    "crack": "crack",
    "cracks": "crack",
    "shatter": "crack",
    "glass_crack": "crack",
    "windshield_crack": "crack",
    "paint_damage": "paint_damage",
    "paint_peel": "paint_damage",
    "paint_chip": "paint_damage",
    "scuff": "paint_damage",
    "broken_headlight": "broken_headlight",
    "headlight_damage": "broken_headlight",
    "lamp_broken": "broken_headlight",
    "broken_taillight": "broken_taillight",
    "taillight_damage": "broken_taillight",
    "bumper_damage": "bumper_damage",
    "bumper_dent": "bumper_damage",
    "bumper_crack": "bumper_damage",
    "damaged_mirror": "damaged_mirror",
    "mirror_damage": "damaged_mirror",
    "broken_mirror": "damaged_mirror",
    "wheel_damage": "wheel_damage",
    "rim_damage": "wheel_damage",
    "tyre_damage": "wheel_damage",
    "tire_flat": "wheel_damage",
}


class VehicleDamageDetector:
    """
    AI Vehicle Damage Detector (Phase 2):
    1. YOLOv8 detection / segmentation inference when trained weights (`damage_best.pt`) are present.
    2. Preprocessed OpenCV multi-cue feature pipeline (`OPENCV_CV_PIPELINE`) using CLAHE illumination
       normalization, bilateral denoising, morphological top/black-hat contrast, edge-density, and
       geometric shape descriptors across all 9 standardized damage categories.
    Never emits hardcoded or randomized detections on clean images.
    """

    def __init__(self, model_weights_path: str = "ai_models/damage_detection/weights/damage_best.pt"):
        self.model_weights_path = model_weights_path
        self.yolo_model = None
        self.is_custom_yolo_loaded = False
        self.part_localizer = VehiclePartLocalizer()
        self._load_model()

    def _load_model(self) -> None:
        """Attempts to load fine-tuned YOLOv8 vehicle damage detection/segmentation weights."""
        if os.path.exists(self.model_weights_path):
            try:
                from ultralytics import YOLO
                self.yolo_model = YOLO(self.model_weights_path)
                self.is_custom_yolo_loaded = True
                print(f"[AI DAMAGE] Loaded trained YOLOv8 damage model from {self.model_weights_path}")
            except Exception as exc:
                print(f"[AI DAMAGE NOTICE] Unable to load YOLO weights ({exc}). Using OpenCV CV pipeline.")
        else:
            print("[AI DAMAGE NOTICE] Custom damage_best.pt weights not found. Using preprocessed OpenCV CV pipeline.")

    @staticmethod
    def normalize_damage_category(raw_label: str) -> str:
        clean = (raw_label or "scratch").strip().lower().replace(" ", "_").replace("-", "_")
        return DAMAGE_CLASS_ALIASES.get(clean, "scratch" if "scratch" in clean else ("dent" if "dent" in clean else "paint_damage"))

    @staticmethod
    def preprocess_image(image: np.ndarray) -> np.ndarray:
        """Normalizes lighting & shadows with CLAHE on L-channel while denoising texture."""
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
        l_norm = clahe.apply(l_ch)
        merged = cv2.merge((l_norm, a_ch, b_ch))
        norm_bgr = cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
        return cv2.bilateralFilter(norm_bgr, 7, 55, 55)

    @staticmethod
    def _normalized_coords(x: int, y: int, bw: int, bh: int, img_w: int, img_h: int) -> Dict[str, float]:
        safe_w = max(1, img_w)
        safe_h = max(1, img_h)
        return {
            "x_center": round((x + bw / 2.0) / safe_w, 4),
            "y_center": round((y + bh / 2.0) / safe_h, 4),
            "w_norm": round(bw / safe_w, 4),
            "h_norm": round(bh / safe_h, 4),
        }

    def detect_damages(self, image_path: str, angle: str = "front") -> Tuple[List[Dict[str, Any]], str, str]:
        """
        Detects visible vehicle damage across the 9 standardized categories.
        Returns: (damages, annotated_image_path, detection_mode).
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found at {image_path}")

        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Unable to decode image from {image_path}")

        h, w, _ = image.shape
        damages: List[Dict[str, Any]] = []
        detection_mode = "OPENCV_CV_PIPELINE"

        if self.is_custom_yolo_loaded and self.yolo_model is not None:
            try:
                results = self.yolo_model.predict(image, conf=0.35, verbose=False)
                has_masks = bool(results and getattr(results[0], "masks", None) is not None)
                detection_mode = "YOLO_SEG_INFERENCE" if has_masks else "YOLO_INFERENCE"
                for r in results:
                    boxes = r.boxes
                    for idx, box in enumerate(boxes):
                        b = box.xyxy[0].cpu().numpy().astype(int)
                        cls_id = int(box.cls[0].cpu().numpy())
                        conf = float(box.conf[0].cpu().numpy())
                        raw_name = self.yolo_model.names.get(cls_id, "scratch")
                        dtype = self.normalize_damage_category(str(raw_name))

                        x1, y1 = max(0, int(b[0])), max(0, int(b[1]))
                        bw = max(1, min(w - x1, int(b[2] - b[0])))
                        bh = max(1, min(h - y1, int(b[3] - b[1])))
                        area_ratio = (bw * bh) / float(max(1, w * h))
                        severity = "minor" if area_ratio < 0.03 else ("moderate" if area_ratio < 0.12 else "severe")

                        item: Dict[str, Any] = {
                            "damage_type": dtype,
                            "severity": severity,
                            "confidence_score": round(conf, 3),
                            "bounding_box": {"x": x1, "y": y1, "w": bw, "h": bh},
                            "damage_coordinates": self._normalized_coords(x1, y1, bw, bh, w, h),
                            "is_new_damage": False,
                        }
                        if has_masks and r.masks is not None and idx < len(r.masks.xyn):
                            poly = r.masks.xyn[idx]
                            item["mask_polygon"] = [[round(float(px), 4), round(float(py), 4)] for px, py in poly[:24]]
                        damages.append(item)
            except Exception as exc:
                print(f"[AI DAMAGE] YOLO inference warning ({exc}); using OpenCV CV pipeline.")
                detection_mode = "OPENCV_CV_PIPELINE"
                damages = []

        if detection_mode == "OPENCV_CV_PIPELINE":
            preprocessed = self.preprocess_image(image)
            damages = self._cv_feature_detection(preprocessed, angle=angle)

        # Phase 3: Localize every damage finding to an exact standardized vehicle body part
        if damages:
            damages = self.part_localizer.localize_damages(image, damages, angle=angle)

        annotated_img = self._annotate_image(image.copy(), damages, detection_mode)
        out_dir = Path("static/inspections")
        out_dir.mkdir(parents=True, exist_ok=True)
        annotated_path = str(out_dir / f"annotated_{Path(image_path).name}")
        cv2.imwrite(annotated_path, annotated_img)

        return damages, annotated_path, detection_mode

    def _classify_cv_region(
        self,
        angle: str,
        x: int,
        y: int,
        bw: int,
        bh: int,
        area: float,
        img_w: int,
        img_h: int,
        edge_density: float,
        sat_mean: float,
    ) -> str:
        """Maps real geometric & texture cues + perspective angle into the 9 damage classes cleanly."""
        aspect = float(bw) / float(max(1, bh))
        cx = (x + bw / 2.0) / float(max(1, img_w))
        cy = (y + bh / 2.0) / float(max(1, img_h))
        clean_ang = (angle or "front").strip().lower()

        # Glass/lamp sharp branching edges
        if clean_ang in ("bonnet_windshield", "front", "rear") and cy < 0.42 and edge_density > 0.16 and aspect < 2.2:
            if clean_ang == "bonnet_windshield":
                return "crack"
        if clean_ang == "front" and 0.40 <= cy <= 0.68 and (cx < 0.25 or cx > 0.75) and edge_density > 0.14:
            return "broken_headlight"
        if clean_ang == "rear" and 0.38 <= cy <= 0.66 and (cx < 0.25 or cx > 0.75) and edge_density > 0.14:
            return "broken_taillight"
        if clean_ang == "wheels_tyres" or (clean_ang in ("left", "right") and cy > 0.65 and (cx < 0.30 or cx > 0.70)):
            return "wheel_damage"
        if clean_ang in ("left", "right") and 0.30 <= cy <= 0.50 and edge_density > 0.15 and area < (img_w * img_h * 0.04):
            if cx < 0.35 or cx > 0.65:
                return "damaged_mirror"
        if clean_ang in ("front", "rear") and cy > 0.65:
            return "bumper_damage"

        # Surface morphology cues: elongated high-gradient lines = scratch, irregular edges = crack, low-edge broad blob = dent/paint_damage
        if aspect >= 2.6 or aspect <= 0.38:
            return "scratch"
        if edge_density > 0.22 and area < (img_w * img_h * 0.06):
            return "crack"
        if sat_mean < 45.0 and area > (img_w * img_h * 0.015):
            return "dent"
        return "paint_damage"

    def _cv_feature_detection(self, image: np.ndarray, angle: str = "front") -> List[Dict[str, Any]]:
        """
        Pure Computer Vision anomaly detector (CLAHE-normalized black-hat + top-hat + Canny edges).
        Returns empty list when the surface has no anomalous discontinuities.
        """
        h, w = image.shape[:2]
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        # Combine dark cracks/scratches (blackhat) & bright paint/scrape reflections (tophat)
        k_size = max(9, int(min(h, w) * 0.06) | 1)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k_size, k_size))
        blackhat = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
        tophat = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)
        combined = cv2.addWeighted(blackhat, 0.65, tophat, 0.65, 0)

        _, thresh = cv2.threshold(combined, 50, 255, cv2.THRESH_BINARY)
        edges = cv2.Canny(gray, 80, 185)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        min_area = max(90.0, float(w * h) * 0.0014)
        max_area = float(w * h) * 0.14
        margin_x = int(w * 0.04)
        margin_y = int(h * 0.04)
        damages: List[Dict[str, Any]] = []

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if not (min_area <= area <= max_area):
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            # Exclude outer frame borders, long whole-panel seams, roof silhouettes, and wide horizontal lines
            if x <= margin_x or y <= margin_y or (x + bw) >= (w - margin_x) or (y + bh) >= (h - margin_y):
                continue
            if bw > (w * 0.45) and bh > (h * 0.35):
                continue

            roi_gray = gray[y:y + bh, x:x + bw]
            roi_comb = combined[y:y + bh, x:x + bw]
            roi_edges = edges[y:y + bh, x:x + bw]
            roi_sat = hsv[y:y + bh, x:x + bw, 1]

            contrast_peak = float(np.percentile(roi_comb, 90)) if roi_comb.size > 0 else 0.0
            edge_density = float(np.count_nonzero(roi_edges)) / float(max(1, bw * bh))
            sat_mean = float(np.mean(roi_sat)) if roi_sat.size > 0 else 50.0
            gray_mean = float(np.mean(roi_gray)) if roi_gray.size > 0 else 128.0
            gray_std = float(np.std(roi_gray)) if roi_gray.size > 0 else 0.0

            # Suppress uniform dark objects (e.g. clean black tyres/window trim) & soft lighting reflections
            if gray_mean < 60.0 and gray_std < 24.0:
                continue
            if contrast_peak < 52.0 or (edge_density < 0.03 and contrast_peak < 65.0):
                continue

            dtype = self._classify_cv_region(
                angle=angle,
                x=x,
                y=y,
                bw=bw,
                bh=bh,
                area=area,
                img_w=w,
                img_h=h,
                edge_density=edge_density,
                sat_mean=sat_mean,
            )
            conf = min(0.89, max(0.45, 0.42 + (contrast_peak / 220.0) + min(0.25, edge_density)))
            area_ratio = area / float(max(1, w * h))
            severity = "minor" if area_ratio < 0.025 else ("moderate" if area_ratio < 0.10 else "severe")

            damages.append({
                "damage_type": dtype,
                "severity": severity,
                "confidence_score": round(conf, 3),
                "bounding_box": {"x": int(x), "y": int(y), "w": int(bw), "h": int(bh)},
                "damage_coordinates": self._normalized_coords(x, y, bw, bh, w, h),
                "is_new_damage": False,
            })

        return sorted(damages, key=lambda d: d["confidence_score"], reverse=True)[:8]

    def _annotate_image(self, image: np.ndarray, damages: List[Dict[str, Any]], mode: str) -> np.ndarray:
        """Draws color-coded bounding boxes and damage category tags."""
        for d in damages:
            bbox = d["bounding_box"]
            x, y, bw, bh = bbox["x"], bbox["y"], bbox["w"], bbox["h"]
            dtype = str(d["damage_type"]).upper()
            conf = float(d["confidence_score"])
            is_new = bool(d.get("is_new_damage", False))

            color = (0, 0, 255) if is_new else ((0, 165, 255) if dtype in ("DENT", "BUMPER_DAMAGE") else (0, 215, 255))
            cv2.rectangle(image, (x, y), (x + bw, y + bh), color, 2)
            part_tag = str(d.get("vehicle_part") or "").strip()
            prefix = f"{part_tag}: " if part_tag else ""
            label = f"{prefix}{dtype} ({int(conf * 100)}%)" + (" [NEW]" if is_new else "")
            (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1)
            cv2.rectangle(image, (x, max(0, y - lh - 8)), (x + lw + 6, max(lh + 8, y)), color, -1)
            cv2.putText(image, label, (x + 3, max(lh + 2, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 1, cv2.LINE_AA)

        cv2.putText(image, f"Engine: {mode}", (14, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (50, 255, 120), 2, cv2.LINE_AA)
        return image
