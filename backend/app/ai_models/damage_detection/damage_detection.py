import os
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

import cv2
import joblib
import numpy as np
import requests

from app.ai_models.damage_detection.image_validator import VehicleImageValidator
from app.ai_models.damage_detection.part_localization import VehiclePartLocalizer
from app.ai_models.damage_detection.patch_features import extract_patch_features
from app.core.config import settings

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
    "windshield_damage",
)

ROBOFLOW_PART_HINTS = {
    "front_bumper_dent": "Front bumper",
    "rear_bumper_dent": "Rear bumper",
    "bonnet_dent": "Bonnet",
    "roof_dent": "Roof",
    "front_windscreen_damage": "Windshield",
    "rear_windscreen_damage": "Rear windshield",
}

ROBOFLOW_IGNORED_LABELS = {"", "clean", "no_damage", "no_dmg", "intact", "normal", "none", "undamaged", "car"}

DAMAGE_CLASS_ALIASES = {
    "scratch": "scratch",
    "scratches": "scratch",
    "minor_scratches": "scratch",
    "surface_scratch": "scratch",
    "scrape": "scratch",
    "scr": "scratch",
    "dent": "dent",
    "dents": "dent",
    "ding": "dent",
    "bodypanel_dent": "dent",
    "bonnet_dent": "dent",
    "boot_dent": "dent",
    "doorouter_dent": "dent",
    "fender_dent": "dent",
    "quaterpanel_dent": "dent",
    "pillar_dent": "dent",
    "roof_dent": "dent",
    "runningboard_dent": "dent",
    "runningboard_damage": "dent",
    "minor_deformation": "dent",
    "moderate_deformation": "dent",
    "severe_deformation": "dent",
    "crack": "crack",
    "cracks": "crack",
    "shatter": "crack",
    "car_part_crack": "crack",
    "glass_crack": "windshield_damage",
    "glass_shatter": "windshield_damage",
    "windshield_damage": "windshield_damage",
    "windshield_crack": "windshield_damage",
    "front_windscreen_damage": "windshield_damage",
    "rear_windscreen_damage": "windshield_damage",
    "paint_damage": "paint_damage",
    "paint_peel": "paint_damage",
    "paint_chip": "paint_damage",
    "paint_chips": "paint_damage",
    "scuff": "paint_damage",
    "broken_headlight": "broken_headlight",
    "headlight_damage": "broken_headlight",
    "lamp_broken": "broken_headlight",
    "lamp_crack": "broken_headlight",
    "signlight_damage": "broken_headlight",
    "broken_taillight": "broken_taillight",
    "taillight_damage": "broken_taillight",
    "bumper_damage": "bumper_damage",
    "bumper_dent": "bumper_damage",
    "bumper_crack": "bumper_damage",
    "front_bumper_dent": "bumper_damage",
    "rear_bumper_dent": "bumper_damage",
    "damaged_mirror": "damaged_mirror",
    "mirror_damage": "damaged_mirror",
    "broken_mirror": "damaged_mirror",
    "sidemirror_damage": "damaged_mirror",
    "side_mirror_crack": "damaged_mirror",
    "wheel_damage": "wheel_damage",
    "rim_damage": "wheel_damage",
    "tyre_damage": "wheel_damage",
    "tire_flat": "wheel_damage",
    "flat_tire": "wheel_damage",
}


class VehicleDamageDetector:
    """
    AI Vehicle Damage Detector (Phase 2):
    1. YOLOv8 detection / segmentation inference when trained weights (`damage_best.pt`) are present.
    2. Roboflow Hosted Vision API (`ROBOFLOW_API_KEY` + configured/workspace `ROBOFLOW_MODEL_ID`) for real
       cloud inference on single photos and Entry-vs-Exit comparisons.
    3. Trained Clean-vs-Damaged ML verifier (`damage_verifier.joblib`) + preprocessed OpenCV anomaly pipeline
       (`TRAINED_CV_PIPELINE` / `OPENCV_CV_PIPELINE`), filtering out clean vehicle body/light/wheel false positives.
    Never emits hardcoded or randomized detections on clean images.
    """

    def __init__(
        self,
        model_weights_path: str = "ai_models/damage_detection/weights/damage_best.pt",
        use_remote_api: bool = True,
    ):
        self.model_weights_path = model_weights_path
        self.use_remote_api = use_remote_api
        self.yolo_model = None
        self.is_custom_yolo_loaded = False
        self.damage_verifier: Optional[Dict[str, Any]] = None
        self.is_verifier_loaded = False
        self._resolved_rf_model: Optional[str] = None
        self._rf_lookup_done = False
        self.part_localizer = VehiclePartLocalizer()
        self._load_model()

    @staticmethod
    def _resolve_backend_asset(rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        if p.exists():
            return p
        backend_root = Path(__file__).resolve().parents[3]
        candidate = backend_root / rel_or_abs
        return candidate if candidate.exists() else p

    def _load_model(self) -> None:
        """Loads trained YOLOv8 weights (if present), trained ML verifier, and checks Roboflow config."""
        w_path = self._resolve_backend_asset(self.model_weights_path)
        if w_path.exists():
            try:
                from ultralytics import YOLO
                self.yolo_model = YOLO(str(w_path))
                self.is_custom_yolo_loaded = True
                print(f"[AI DAMAGE] Loaded trained YOLOv8 damage model from {w_path}")
            except Exception as exc:
                print(f"[AI DAMAGE NOTICE] Unable to load YOLO weights ({exc}). Checking verifier/Roboflow.")

        v_path = self._resolve_backend_asset(settings.DAMAGE_VERIFIER_MODEL_PATH)
        if v_path.exists():
            try:
                self.damage_verifier = joblib.load(v_path)
                self.is_verifier_loaded = True
                print(f"[AI DAMAGE] Loaded trained Clean-vs-Damaged ML verifier from {v_path}")
            except Exception as exc:
                print(f"[AI DAMAGE NOTICE] Unable to load damage verifier ({exc}).")

        if not self.is_custom_yolo_loaded and not self.is_verifier_loaded:
            print("[AI DAMAGE NOTICE] Custom damage_best.pt weights not found. Using preprocessed OpenCV CV pipeline.")

    def _resolve_roboflow_model_id(self) -> Optional[str]:
        """Resolves explicit ROBOFLOW_MODEL_ID or discovers the user's deployed workspace model."""
        if not self.use_remote_api:
            return None
        api_key = (settings.ROBOFLOW_API_KEY or "").strip()
        if not api_key:
            return None
        explicit = (settings.ROBOFLOW_MODEL_ID or "").strip().strip("/")
        if explicit:
            return explicit
        if self._rf_lookup_done:
            return self._resolved_rf_model

        self._rf_lookup_done = True
        try:
            root_res = requests.get("https://api.roboflow.com/", params={"api_key": api_key}, timeout=6)
            if root_res.status_code != 200:
                return None
            workspace = str(root_res.json().get("workspace") or "").strip()
            if not workspace:
                return None
            ws_res = requests.get(f"https://api.roboflow.com/{workspace}", params={"api_key": api_key}, timeout=8)
            if ws_res.status_code != 200:
                return None
            projects = ws_res.json().get("workspace", {}).get("projects", [])
            for proj in projects:
                proj_id = str(proj.get("id") or "").strip()
                if not proj_id:
                    continue
                proj_res = requests.get(f"https://api.roboflow.com/{proj_id}", params={"api_key": api_key}, timeout=8)
                if proj_res.status_code != 200:
                    continue
                for ver in proj_res.json().get("versions", []):
                    model_info = ver.get("model") or {}
                    ver_id = str(ver.get("id") or "").strip()
                    if model_info.get("endpoint") or ver_id:
                        parts = ver_id.split("/")
                        self._resolved_rf_model = "/".join(parts[-2:]) if len(parts) >= 2 else ver_id
                        print(f"[AI DAMAGE] Auto-discovered Roboflow workspace model: {self._resolved_rf_model}")
                        return self._resolved_rf_model
        except Exception as exc:
            print(f"[AI DAMAGE] Roboflow workspace lookup skipped: {exc}")
        return None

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

    def _predict_roboflow(self, image_path: str, img_w: int, img_h: int) -> Optional[List[Dict[str, Any]]]:
        """Runs hosted Roboflow Serverless / Inference API if key and model ID are available."""
        model_id = self._resolve_roboflow_model_id()
        api_key = (settings.ROBOFLOW_API_KEY or "").strip()
        if not model_id or not api_key:
            return None

        endpoint = f"{settings.ROBOFLOW_API_URL.rstrip('/')}/{model_id}"
        try:
            with open(image_path, "rb") as fh:
                resp = requests.post(
                    endpoint,
                    params={"api_key": api_key, "confidence": settings.ROBOFLOW_CONFIDENCE},
                    files={"file": (Path(image_path).name, fh, "image/jpeg")},
                    timeout=20,
                )
            if resp.status_code != 200:
                print(f"[AI DAMAGE] Roboflow API status {resp.status_code}; using local trained pipeline.")
                return None

            payload = resp.json()
            damages: List[Dict[str, Any]] = []
            for pred in payload.get("predictions", []):
                raw_cls = str(pred.get("class") or "").strip()
                clean_cls = raw_cls.lower().replace(" ", "_").replace("-", "_")
                if clean_cls in ROBOFLOW_IGNORED_LABELS or clean_cls.isdigit():
                    continue

                conf = float(pred.get("confidence", 0.0))
                if conf < (settings.ROBOFLOW_CONFIDENCE / 100.0):
                    continue

                xc = float(pred.get("x", 0.0))
                yc = float(pred.get("y", 0.0))
                bw = max(4, int(pred.get("width", 0.0)))
                bh = max(4, int(pred.get("height", 0.0)))
                x1 = max(0, int(xc - bw / 2.0))
                y1 = max(0, int(yc - bh / 2.0))
                bw = max(4, min(img_w - x1, bw))
                bh = max(4, min(img_h - y1, bh))

                dtype = self.normalize_damage_category(raw_cls)
                area_ratio = (bw * bh) / float(max(1, img_w * img_h))
                severity = "minor" if area_ratio < 0.03 else ("moderate" if area_ratio < 0.12 else "severe")

                item: Dict[str, Any] = {
                    "damage_type": dtype,
                    "severity": severity,
                    "confidence_score": round(conf, 3),
                    "bounding_box": {"x": x1, "y": y1, "w": bw, "h": bh},
                    "damage_coordinates": self._normalized_coords(x1, y1, bw, bh, img_w, img_h),
                    "is_new_damage": False,
                }
                hint_part = ROBOFLOW_PART_HINTS.get(clean_cls)
                if hint_part:
                    item["vehicle_part"] = hint_part
                    item["part_confidence"] = round(conf, 3)
                    item["part_localization_method"] = "ROBOFLOW_CLASS_PART"
                damages.append(item)

            return sorted(damages, key=lambda d: d["confidence_score"], reverse=True)[:10]
        except Exception as exc:
            print(f"[AI DAMAGE] Roboflow API request warning ({exc}); using local trained pipeline.")
            return None

    def _verify_candidate_damage(self, raw_image: np.ndarray, bbox: Dict[str, int]) -> Optional[float]:
        """Scores a candidate region with the trained Clean-vs-Damaged ensemble classifier."""
        if not self.is_verifier_loaded or not self.damage_verifier:
            return None
        feats = extract_patch_features(raw_image, bbox).reshape(1, -1)
        w_hgb = float(self.damage_verifier.get("ensemble_weights", {}).get("hgb", 0.65))
        w_rf = float(self.damage_verifier.get("ensemble_weights", {}).get("rf", 0.35))
        p_hgb = float(self.damage_verifier["hgb_model"].predict_proba(feats)[0, 1])
        p_rf = float(self.damage_verifier["rf_model"].predict_proba(feats)[0, 1])
        return w_hgb * p_hgb + w_rf * p_rf

    def detect_with_validation(self, image_path: str, angle: str = "front") -> Dict[str, Any]:
        """
        Full validated detection flow:
        1. Validates blur, lighting, screen/screenshot artifacts, vehicle presence & viewing angle.
        2. Crops the primary vehicle region (excluding background walls/roads/clutter).
        3. Runs YOLOv8 -> Roboflow Vision API -> Multi-scale Trained CV+ML detector on cropped ROI.
        4. Projects boxes back to full-frame coordinates & enriches part + sub-location labels.
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found at {image_path}")

        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Unable to decode image from {image_path}")

        h, w, _ = image.shape
        validation = VehicleImageValidator.validate_and_prepare(image, declared_angle=angle)
        crop_box = validation["crop_box"]
        roi_img = validation["cropped_bgr"] if validation.get("vehicle_detected") else image
        offset_x = int(crop_box["x"]) if validation.get("vehicle_detected") else 0
        offset_y = int(crop_box["y"]) if validation.get("vehicle_detected") else 0
        rh, rw = roi_img.shape[:2]

        damages: List[Dict[str, Any]] = []
        detection_mode = "OPENCV_CV_PIPELINE"
        detection_failed = False

        if self.is_custom_yolo_loaded and self.yolo_model is not None:
            try:
                results = self.yolo_model.predict(roi_img, conf=0.32, verbose=False)
                has_masks = bool(results and getattr(results[0], "masks", None) is not None)
                detection_mode = "YOLO_SEG_INFERENCE" if has_masks else "YOLO_INFERENCE"
                for r in results:
                    for idx, box in enumerate(r.boxes):
                        b = box.xyxy[0].cpu().numpy().astype(int)
                        cls_id = int(box.cls[0].cpu().numpy())
                        conf = float(box.conf[0].cpu().numpy())
                        raw_name = self.yolo_model.names.get(cls_id, "scratch")
                        dtype = self.normalize_damage_category(str(raw_name))

                        x1 = max(0, min(w - 1, offset_x + int(b[0])))
                        y1 = max(0, min(h - 1, offset_y + int(b[1])))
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
                            item["mask_polygon"] = [
                                [round((offset_x + float(px) * rw) / max(1, w), 4), round((offset_y + float(py) * rh) / max(1, h), 4)]
                                for px, py in poly[:24]
                            ]
                        damages.append(item)
            except Exception as exc:
                print(f"[AI DAMAGE] YOLO inference warning ({exc}); checking Roboflow/CV pipeline.")
                detection_mode = "OPENCV_CV_PIPELINE"
                detection_failed = True
                damages = []

        if detection_mode == "OPENCV_CV_PIPELINE":
            rf_damages = self._predict_roboflow(image_path, w, h)
            if rf_damages is not None:
                damages = rf_damages
                detection_mode = "ROBOFLOW_API"

        if detection_mode == "OPENCV_CV_PIPELINE":
            try:
                preprocessed = self.preprocess_image(roi_img)
                raw_roi_damages = self._cv_feature_detection(preprocessed, angle=angle, raw_image=roi_img)
                damages = []
                for item in raw_roi_damages:
                    bx = item["bounding_box"]
                    fx = max(0, min(w - 1, offset_x + bx["x"]))
                    fy = max(0, min(h - 1, offset_y + bx["y"]))
                    fw = max(1, min(w - fx, bx["w"]))
                    fh = max(1, min(h - fy, bx["h"]))
                    item_copy = dict(item)
                    item_copy["bounding_box"] = {"x": fx, "y": fy, "w": fw, "h": fh}
                    item_copy["damage_coordinates"] = self._normalized_coords(fx, fy, fw, fh, w, h)
                    damages.append(item_copy)
                if self.is_verifier_loaded:
                    detection_mode = "TRAINED_CV_PIPELINE"
            except Exception as exc:
                print(f"[AI DAMAGE] Local CV detection error: {exc}")
                detection_failed = True
                damages = []

        # Localize every damage finding to an exact standardized vehicle body part & sub-location
        if damages:
            damages = self.part_localizer.localize_damages(image, damages, angle=angle)

        annotated_img = self._annotate_image(image.copy(), damages, detection_mode)
        out_dir = Path("static/inspections")
        out_dir.mkdir(parents=True, exist_ok=True)
        annotated_path = str(out_dir / f"annotated_{Path(image_path).name}")
        cv2.imwrite(annotated_path, annotated_img)

        return {
            "damages": damages,
            "annotated_path": annotated_path,
            "detection_mode": detection_mode,
            "detection_failed": detection_failed,
            "validation": validation,
        }

    def detect_damages(self, image_path: str, angle: str = "front") -> Tuple[List[Dict[str, Any]], str, str]:
        """
        Detects visible vehicle damage across the 10 standardized categories.
        Returns: (damages, annotated_image_path, detection_mode).
        """
        res = self.detect_with_validation(image_path, angle=angle)
        return res["damages"], res["annotated_path"], res["detection_mode"]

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

    def _cv_feature_detection(
        self,
        image: np.ndarray,
        angle: str = "front",
        raw_image: Optional[np.ndarray] = None,
    ) -> List[Dict[str, Any]]:
        """
        Pure Computer Vision anomaly detector (CLAHE-normalized black-hat + top-hat + Canny edges).
        Returns empty list when the surface has no anomalous discontinuities.
        """
        h, w = image.shape[:2]
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        # Combine fine scratches/cracks & larger panel dents/crush deformations
        k_size = max(9, int(min(h, w) * 0.06) | 1)
        k_coarse = max(17, int(min(h, w) * 0.14) | 1)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k_size, k_size))
        kernel_coarse = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_coarse, k_coarse))
        blackhat = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
        tophat = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)
        bh_coarse = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel_coarse)
        comb_fine = cv2.addWeighted(blackhat, 0.65, tophat, 0.65, 0)
        combined = np.maximum(comb_fine, (bh_coarse * 0.78).astype(np.uint8))

        _, thresh = cv2.threshold(combined, 50, 255, cv2.THRESH_BINARY)
        edges = cv2.Canny(gray, 80, 185)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        min_area = max(90.0, float(w * h) * 0.0014)
        max_area = float(w * h) * 0.42
        margin_x = int(w * 0.03)
        margin_y = int(h * 0.03)
        damages: List[Dict[str, Any]] = []

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if not (min_area <= area <= max_area):
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            if x <= margin_x or y <= margin_y or (x + bw) >= (w - margin_x) or (y + bh) >= (h - margin_y):
                continue
            if bw > (w * 0.72) and bh > (h * 0.62):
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
            bbox_dict = {"x": int(x), "y": int(y), "w": int(bw), "h": int(bh)}
            verifier_prob = self._verify_candidate_damage(raw_image if raw_image is not None else image, bbox_dict)
            if verifier_prob is not None:
                threshold = float((self.damage_verifier or {}).get("threshold", 0.60))
                severe_fracture = (edge_density >= 0.22 and contrast_peak >= 85.0 and verifier_prob >= 0.42)
                if verifier_prob < threshold and not severe_fracture:
                    continue
                conf = min(0.95, round(0.55 * verifier_prob + 0.45 * conf, 3))

            area_ratio = area / float(max(1, w * h))
            severity = "minor" if area_ratio < 0.025 else ("moderate" if area_ratio < 0.10 else "severe")

            damages.append({
                "damage_type": dtype,
                "severity": severity,
                "confidence_score": round(conf, 3),
                "bounding_box": bbox_dict,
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
