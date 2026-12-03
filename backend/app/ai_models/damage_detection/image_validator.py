"""
Vehicle Image Validation, Screen Rejection, Foreground Cropping & Angle Estimation (Phase 2/4).
Validates every BEFORE (ENTRY) and AFTER (EXIT) inspection photograph before AI comparison:
- Checks resolution, sharpness (blur), exposure, and dynamic range.
- Detects and rejects photographs of screens, monitors, or UI screenshots (FFT moire + bezel/chrome).
- Localizes and crops the primary vehicle ROI, excluding surrounding backgrounds.
- Estimates viewing angle (FRONT, REAR, LEFT, RIGHT, TOP, CLOSE-UP) and verifies ENTRY/EXIT match.
"""

from typing import Any, Dict, List, Optional, Tuple
import cv2
import numpy as np


CANONICAL_ANGLES = ("FRONT", "REAR", "LEFT", "RIGHT", "TOP", "CLOSE-UP")

DECLARED_TO_CANONICAL = {
    "front": "FRONT",
    "rear": "REAR",
    "back": "REAR",
    "left": "LEFT",
    "right": "RIGHT",
    "bonnet_windshield": "FRONT",
    "top": "TOP",
    "roof": "TOP",
    "wheels_tyres": "SIDE",
    "damage": "CLOSE-UP",
    "close_up": "CLOSE-UP",
    "closeup": "CLOSE-UP",
    "interior": "INTERIOR",
}


class VehicleImageValidator:
    """Validates image suitability, screen authenticity, vehicle crop ROI, and viewing angle."""

    @staticmethod
    def _detect_screen_photo(image_bgr: np.ndarray) -> Tuple[bool, float, Optional[str]]:
        """
        Detects photographs of digital screens (laptop/monitor/phone) and UI screenshots:
        1. Periodic display pixel-grid / moire spikes in 2D FFT magnitude spectrum.
        2. RGB chromatic subpixel aliasing across scanlines.
        3. Straight dark outer monitor bezel framing a bright viewport + synthetic top UI chrome bar.
        """
        h, w = image_bgr.shape[:2]
        if min(h, w) < 120:
            return False, 0.0, None

        # 1) Native central crop FFT moire periodicity check (unresized preserves 2px display grids)
        ch, cw = min(220, h), min(220, w)
        y0, x0 = (h - ch) // 2, (w - cw) // 2
        native_gray = cv2.cvtColor(image_bgr[y0:y0 + ch, x0:x0 + cw], cv2.COLOR_BGR2GRAY).astype(np.float32)
        win = np.outer(np.hanning(ch), np.hanning(cw)).astype(np.float32)
        f = np.fft.fftshift(np.fft.fft2((native_gray - float(np.mean(native_gray))) * win))
        mag = np.log1p(np.abs(f))
        cy, cx = ch // 2, cw // 2
        yy, xx = np.ogrid[:ch, :cw]
        dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
        ring = mag[(dist >= 16.0) & (dist <= min(ch, cw) * 0.45)]
        moire_ratio = float(np.percentile(ring, 99.6) / max(1e-3, float(np.median(ring)))) if ring.size else 1.0

        resized = cv2.resize(image_bgr, (320, 240))
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY).astype(np.float32)

        # 2) Scanline RGB subpixel striping variance
        b_ch, g_ch, r_ch = cv2.split(image_bgr.astype(np.float32))
        rb_diff = np.abs(r_ch - b_ch)
        hp_rb = cv2.Laplacian(rb_diff, cv2.CV_32F)
        subpixel_energy = float(np.percentile(np.abs(hp_rb), 95))

        # 3) Monitor/laptop dark outer bezel enclosing bright illuminated screen + UI chrome bars
        top_strip = resized[:26, :, :]
        top_flat_frac = float(np.mean(np.abs(np.diff(cv2.cvtColor(top_strip, cv2.COLOR_BGR2GRAY).astype(np.float32), axis=1)) < 1.5))
        edges = cv2.Canny(gray.astype(np.uint8), 65, 165)
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180.0, threshold=75, minLineLength=90, maxLineGap=10)
        long_h = 0
        long_v = 0
        if lines is not None:
            for x1, y1, x2, y2 in np.reshape(lines, (-1, 4)):
                dx, dy = abs(int(x2) - int(x1)), abs(int(y2) - int(y1))
                if dx > 120 and dy <= 5:
                    long_h += 1
                elif dy > 90 and dx <= 5:
                    long_v += 1

        edge_top = float(np.mean(gray[:14, :]))
        edge_bot = float(np.mean(gray[-14:, :]))
        edge_left = float(np.mean(gray[:, :18]))
        edge_right = float(np.mean(gray[:, -18:]))
        inner_lum = float(np.mean(gray[35:205, 45:275]))
        dark_bezel = (
            max(edge_top, edge_bot, edge_left, edge_right) < 68.0
            and (inner_lum - max(edge_top, edge_bot, edge_left, edge_right)) >= 60.0
        )

        # Do not trigger on smooth solid studio/test images without genuine screen indicators
        if float(np.std(gray)) < 14.0:
            return False, 0.0, None

        score = 0.0
        reasons: List[str] = []
        if moire_ratio > 2.25 and subpixel_energy > 24.0:
            score += 0.75
            reasons.append("display pixel-grid/moire pattern")
        if dark_bezel and (long_h >= 2 or long_v >= 2):
            score += 0.75
            reasons.append("monitor bezel/illuminated screen frame")
        if long_h >= 3 and long_v >= 2 and top_flat_frac > 0.70:
            score += 0.70
            reasons.append("UI chrome bar / digital screenshot layout")

        is_screen = score >= 0.70
        reason_txt = (
            "Image appears to be a photograph of a screen or UI screenshot ("
            + ", ".join(reasons)
            + "). Capture the physical vehicle directly."
            if is_screen
            else None
        )
        return is_screen, round(min(1.0, score), 3), reason_txt

    @staticmethod
    def _localize_vehicle_roi(image_bgr: np.ndarray) -> Tuple[Dict[str, int], bool, float, str]:
        """
        Detects vehicle presence via multi-cue gradient saliency, undercarriage anchor shadows,
        and centered mass envelope, then returns cropped vehicle bounding box (x, y, w, h).
        """
        h, w = image_bgr.shape[:2]
        full_box = {"x": 0, "y": 0, "w": w, "h": h}
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        gray_std = float(np.std(gray))
        p5, p95 = np.percentile(gray, [5, 95])
        dyn_range = float(p95 - p5)

        # Completely blank / uniform image cannot confirm a vehicle
        if gray_std < 8.5 or dyn_range < 18.0:
            return full_box, False, 0.05, "Image lacks visible vehicle surface detail or contrast."

        edges = cv2.Canny(gray, 55, 155)
        edge_density = float(np.count_nonzero(edges)) / float(max(1, h * w))

        # Saliency map emphasizing mid-frame vehicle structure over distant sky/ground strips
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        grad = cv2.magnitude(gx, gy)
        grad_blur = cv2.GaussianBlur(grad, (0, 0), max(3.0, min(h, w) * 0.03))
        norm_grad = grad_blur / max(1e-3, float(np.percentile(grad_blur, 98)))
        norm_grad = np.clip(norm_grad, 0.0, 1.0)

        # Dark undercarriage / tyre band often sits inside lower-middle third
        dark_mask = ((hsv[:, :, 2] < 75) & (hsv[:, :, 1] < 95)).astype(np.float32)
        dark_mask[: int(h * 0.28), :] *= 0.2
        score_map = np.clip(norm_grad * 0.78 + dark_mask * 0.22, 0.0, 1.0)
        binary = (score_map > 0.26).astype(np.uint8) * 255
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(7, int(w * 0.04) | 1), max(7, int(h * 0.04) | 1)))
        closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, k)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        best_box = full_box
        best_area = 0.0
        for cnt in contours:
            area = float(cv2.contourArea(cnt))
            if area < (w * h * 0.06):
                continue
            bx, by, bw, bh = cv2.boundingRect(cnt)
            # Favor central prominent objects over thin frame border strips
            if bw < int(w * 0.16) or bh < int(h * 0.14):
                continue
            if area > best_area:
                best_area = area
                pad_x = int(bw * 0.05)
                pad_y = int(bh * 0.05)
                cx1 = max(0, bx - pad_x)
                cy1 = max(0, by - pad_y)
                cx2 = min(w, bx + bw + pad_x)
                cy2 = min(h, by + bh + pad_y)
                best_box = {"x": cx1, "y": cy1, "w": max(20, cx2 - cx1), "h": max(20, cy2 - cy1)}

        coverage = (best_box["w"] * best_box["h"]) / float(max(1, w * h))
        center_edges = float(np.count_nonzero(edges[int(h * 0.2):int(h * 0.85), int(w * 0.12):int(w * 0.88)])) / float(
            max(1, int(h * 0.65) * int(w * 0.76))
        )

        # Confirm meaningful vehicle structure (edges + coherent region, avoid noisy static/text walls)
        has_vehicle = bool(edge_density >= 0.008 and center_edges >= 0.007 and coverage >= 0.16)
        conf = min(0.95, 0.45 + min(0.25, coverage * 0.35) + min(0.25, center_edges * 3.0))
        note = "Vehicle region localized." if has_vehicle else "No clear vehicle structure detected in frame."
        return best_box, has_vehicle, round(conf, 3), note

    @staticmethod
    def estimate_viewing_angle(crop_bgr: np.ndarray, declared_angle: Optional[str] = None) -> str:
        """
        Estimates camera viewing angle (FRONT, REAR, LEFT, RIGHT, TOP, CLOSE-UP) from the
        cropped vehicle ROI using horizontal symmetry, taillight red density, and silhouette ratio.
        """
        h, w = crop_bgr.shape[:2]
        if h < 40 or w < 40:
            return DECLARED_TO_CANONICAL.get((declared_angle or "front").lower(), "FRONT")

        gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2HSV)
        aspect = w / float(max(1, h))

        # Horizontal flip symmetry of edges around midline (front & rear are bilaterally symmetric)
        mid = w // 2
        left_half = gray[:, :mid]
        right_half = cv2.flip(gray[:, w - mid:], 1)
        sym_diff = float(np.mean(np.abs(left_half.astype(np.float32) - right_half.astype(np.float32))))
        symmetry = max(0.0, 1.0 - (sym_diff / 85.0))

        # Taillight crimson red saturation ratio in mid-height outer edges -> distinguishes REAR vs FRONT
        mid_band = hsv[int(h * 0.30):int(h * 0.72), :, :]
        red_mask = (((mid_band[:, :, 0] < 12) | (mid_band[:, :, 0] > 166)) & (mid_band[:, :, 1] > 110) & (mid_band[:, :, 2] > 60))
        red_ratio = float(np.mean(red_mask))

        # Side profiles show two lower dark tyres at left and right thirds
        lower_band = hsv[int(h * 0.62):int(h * 0.96), :, :]
        left_wheel_dark = float(np.mean((lower_band[:, :int(w * 0.38), 2] < 65)))
        right_wheel_dark = float(np.mean((lower_band[:, int(w * 0.62):, 2] < 65)))

        decl = (declared_angle or "").strip().lower()
        if decl in ("damage", "close_up", "closeup"):
            return "CLOSE-UP"
        if decl in ("top", "roof"):
            return "TOP"

        # Symmetric high-ratio front/rear view vs elongated side view
        if symmetry >= 0.62 and aspect <= 1.75:
            if red_ratio >= 0.022:
                return "REAR"
            return "REAR" if decl in ("rear", "back") else "FRONT"
        if left_wheel_dark > 0.14 and right_wheel_dark > 0.14 and aspect >= 1.25:
            return "RIGHT" if decl == "right" else "LEFT"
        if decl in DECLARED_TO_CANONICAL and DECLARED_TO_CANONICAL[decl] in CANONICAL_ANGLES:
            return DECLARED_TO_CANONICAL[decl]
        return "REAR" if red_ratio >= 0.025 else ("LEFT" if aspect >= 1.55 else "FRONT")

    @classmethod
    def validate_and_prepare(
        cls,
        image_bgr: np.ndarray,
        declared_angle: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Runs complete pre-inspection validation + vehicle crop preparation on a single frame."""
        if image_bgr is None or image_bgr.size == 0:
            return {
                "is_suitable": False,
                "retake_required": True,
                "vehicle_detected": False,
                "is_screen_photo": False,
                "quality_status": "unreadable",
                "warnings": ["Image cannot be decoded; capture a clear vehicle photograph."],
                "crop_box": {"x": 0, "y": 0, "w": 0, "h": 0},
                "cropped_bgr": image_bgr,
                "estimated_angle": "UNKNOWN",
                "blur_score": 0.0,
                "brightness": 0.0,
            }

        h, w = image_bgr.shape[:2]
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        bright = float(np.mean(hsv[:, :, 2]))
        gray_std = float(np.std(gray))

        warnings: List[str] = []
        quality_status = "good"

        if min(h, w) < 60:
            quality_status = "low_resolution"
            warnings.append("Resolution too small; move closer and capture a clear photo.")
        if lap_var < 22.0 and min(h, w) >= 240:
            quality_status = "blurry"
            warnings.append(f"Image is blurry (sharpness={lap_var:.1f}); retake a sharper photo.")
        if bright < 28.0:
            quality_status = "too_dark" if quality_status == "good" else quality_status
            warnings.append(f"Lighting too dark (brightness={bright:.0f}); move to brighter lighting.")
        elif bright > 242.0:
            quality_status = "overexposed" if quality_status == "good" else quality_status
            warnings.append(f"Extreme glare/overexposure (brightness={bright:.0f}); retake photo.")

        is_screen, screen_score, screen_reason = cls._detect_screen_photo(image_bgr)
        if is_screen and screen_reason:
            quality_status = "screen_detected"
            warnings.append(screen_reason)

        crop_box, has_vehicle, vehicle_conf, veh_note = cls._localize_vehicle_roi(image_bgr)
        if not has_vehicle:
            if quality_status == "good":
                quality_status = "no_vehicle_detected"
            warnings.append(veh_note)

        cx, cy, cw, ch = crop_box["x"], crop_box["y"], crop_box["w"], crop_box["h"]
        cropped = image_bgr[cy:cy + ch, cx:cx + cw] if (cw > 10 and ch > 10) else image_bgr
        est_angle = cls.estimate_viewing_angle(cropped, declared_angle=declared_angle)

        is_suitable = (
            quality_status == "good"
            and not is_screen
            and has_vehicle
            and gray_std >= 8.5
        )
        return {
            "is_suitable": is_suitable,
            "retake_required": not is_suitable,
            "vehicle_detected": has_vehicle,
            "vehicle_confidence": vehicle_conf,
            "is_screen_photo": is_screen,
            "screen_score": screen_score,
            "quality_status": quality_status,
            "warnings": warnings,
            "crop_box": crop_box,
            "cropped_bgr": cropped,
            "estimated_angle": est_angle,
            "blur_score": round(lap_var, 2),
            "brightness": round(bright, 2),
        }
