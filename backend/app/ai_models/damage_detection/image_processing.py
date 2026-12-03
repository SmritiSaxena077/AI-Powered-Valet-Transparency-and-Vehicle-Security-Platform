import math
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import cv2
import numpy as np

from app.ai_models.damage_detection.damage_detection import VehicleDamageDetector
from app.ai_models.damage_detection.image_validator import VehicleImageValidator
from app.ai_models.damage_detection.part_localization import VehiclePartLocalizer

CLASSIFICATION_EXISTING = "PRE-EXISTING DAMAGE"
CLASSIFICATION_NEW = "NEW DAMAGE DETECTED"
CLASSIFICATION_NO_NEW = "NO NEW DAMAGE DETECTED"
CLASSIFICATION_INCONCLUSIVE = "INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED"


class VehicleImageComparator:
    """
    Phase 4: Validated, illumination-robust, perspective-aligned Entry vs Exit vehicle comparison engine.
    1. Validates both BEFORE (ENTRY) and AFTER (EXIT) images (vehicle presence, blur, lighting, screen rejection).
    2. Crops primary vehicle ROIs & verifies viewing-angle compatibility.
    3. Aligns EXIT -> ENTRY with ORB + RANSAC homography and normalizes lighting (CLAHE + L-channel gain matching).
    4. Runs independent damage detection on both images plus aligned structural deformation/fracture inspection
       so visibly damaged AFTER vehicles are never falsely marked NO NEW DAMAGE DETECTED.
    5. Never converts inconclusive/mismatched/failed inputs into NO NEW DAMAGE DETECTED.
    """

    def __init__(self, detector: Optional[VehicleDamageDetector] = None):
        self.detector = detector or VehicleDamageDetector()
        self.part_localizer = getattr(self.detector, "part_localizer", VehiclePartLocalizer())

    @staticmethod
    def _match_illumination(ref_img: np.ndarray, mov_img: np.ndarray) -> np.ndarray:
        """Compensates global/local lighting & shadow variance without distorting edge features."""
        lab_ref = cv2.cvtColor(ref_img, cv2.COLOR_BGR2LAB).astype(np.float32)
        lab_mov = cv2.cvtColor(mov_img, cv2.COLOR_BGR2LAB).astype(np.float32)

        mean_r, std_r = cv2.meanStdDev(lab_ref[:, :, 0])
        mean_m, std_m = cv2.meanStdDev(lab_mov[:, :, 0])
        gain = float(std_r[0][0]) / max(1e-3, float(std_m[0][0]))
        gain = min(1.8, max(0.55, gain))
        lab_mov[:, :, 0] = np.clip((lab_mov[:, :, 0] - float(mean_m[0][0])) * gain + float(mean_r[0][0]), 0, 255)
        matched = cv2.cvtColor(lab_mov.astype(np.uint8), cv2.COLOR_LAB2BGR)
        return VehicleDamageDetector.preprocess_image(matched)

    def align_images(
        self,
        base_img: np.ndarray,
        query_img: np.ndarray,
    ) -> Tuple[np.ndarray, Optional[np.ndarray], str, int, int, int]:
        """
        Aligns query (EXIT) frame to base (ENTRY) frame via ORB + RANSAC Homography.
        Returns (aligned_img, homography_matrix, alignment_quality, inlier_count, kp1_count, kp2_count).
        """
        h, w = base_img.shape[:2]
        resized_query = cv2.resize(query_img, (w, h))
        kp1_count = 0
        kp2_count = 0
        try:
            g1 = cv2.cvtColor(base_img, cv2.COLOR_BGR2GRAY)
            g2 = cv2.cvtColor(resized_query, cv2.COLOR_BGR2GRAY)
            orb = cv2.ORB_create(900)
            kp1, des1 = orb.detectAndCompute(g1, None)
            kp2, des2 = orb.detectAndCompute(g2, None)
            kp1_count = len(kp1) if kp1 is not None else 0
            kp2_count = len(kp2) if kp2 is not None else 0

            if des1 is None or des2 is None or kp1_count < 8 or kp2_count < 8:
                return resized_query, None, "direct_resize", 0, kp1_count, kp2_count

            bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
            matches = sorted(bf.match(des2, des1), key=lambda m: m.distance)
            good = matches[:min(len(matches), 65)]
            if len(good) >= 10:
                src_pts = np.float32([kp2[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
                dst_pts = np.float32([kp1[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
                matrix, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
                inliers = int(mask.ravel().sum()) if mask is not None else 0
                if matrix is not None and inliers >= 8:
                    det = float(np.linalg.det(matrix[:2, :2]))
                    # Reject degenerate projective warps (Extreme shear/flip)
                    if 0.25 <= abs(det) <= 4.0:
                        aligned = cv2.warpPerspective(resized_query, matrix, (w, h))
                        return aligned, matrix, "homography_aligned", inliers, kp1_count, kp2_count
        except Exception as exc:
            print(f"[IMAGE ALIGNMENT NOTICE] Homography fallback: {exc}")

        return resized_query, None, "direct_resize", 0, kp1_count, kp2_count

    @staticmethod
    def _transform_bbox(
        bbox: Dict[str, int],
        matrix: Optional[np.ndarray],
        src_w: int,
        src_h: int,
        dst_w: int,
        dst_h: int,
    ) -> Dict[str, int]:
        """Projects a bounding box from original EXIT size through homography into aligned ENTRY frame."""
        sx = dst_w / float(max(1, src_w))
        sy = dst_h / float(max(1, src_h))
        x1 = bbox["x"] * sx
        y1 = bbox["y"] * sy
        x2 = (bbox["x"] + bbox["w"]) * sx
        y2 = (bbox["y"] + bbox["h"]) * sy

        if matrix is not None:
            pts = np.array([[[x1, y1]], [[x2, y1]], [[x2, y2]], [[x1, y2]]], dtype=np.float32)
            warped = cv2.perspectiveTransform(pts, matrix).reshape(-1, 2)
            wx1 = max(0, int(np.min(warped[:, 0])))
            wy1 = max(0, int(np.min(warped[:, 1])))
            wx2 = min(dst_w, int(np.max(warped[:, 0])))
            wy2 = min(dst_h, int(np.max(warped[:, 1])))
            if wx2 > wx1 and wy2 > wy1:
                return {"x": wx1, "y": wy1, "w": wx2 - wx1, "h": wy2 - wy1}

        rx1 = max(0, int(x1))
        ry1 = max(0, int(y1))
        rx2 = min(dst_w, int(x2))
        ry2 = min(dst_h, int(y2))
        return {"x": rx1, "y": ry1, "w": max(1, rx2 - rx1), "h": max(1, ry2 - ry1)}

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

    @staticmethod
    def _patch_structural_delta(entry_prep: np.ndarray, exit_prep: np.ndarray, box: Dict[str, int]) -> float:
        """
        Measures edge & high-frequency structural increase in EXIT vs ENTRY at a specific damage region,
        ignoring uniform illumination/shadow shifts.
        """
        h, w = entry_prep.shape[:2]
        x1 = max(0, box["x"])
        y1 = max(0, box["y"])
        x2 = min(w, box["x"] + box["w"])
        y2 = min(h, box["y"] + box["h"])
        if x2 <= x1 or y2 <= y1:
            return 0.0

        roi_in = cv2.cvtColor(entry_prep[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        roi_out = cv2.cvtColor(exit_prep[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        e_in = cv2.Canny(roi_in, 75, 175)
        e_out = cv2.Canny(roi_out, 75, 175)

        area = float(max(1, (x2 - x1) * (y2 - y1)))
        edge_density_in = float(np.count_nonzero(e_in)) / area
        edge_density_out = float(np.count_nonzero(e_out)) / area
        return max(0.0, edge_density_out - edge_density_in)

    @staticmethod
    def _angles_compatible(ang_in: str, ang_out: str, declared: str) -> bool:
        a1 = (ang_in or "UNKNOWN").upper()
        a2 = (ang_out or "UNKNOWN").upper()
        if "UNKNOWN" in (a1, a2) or "CLOSE-UP" in (a1, a2):
            return True
        if a1 == a2:
            return True
        # bonnet_windshield / front share symmetry axis
        if {a1, a2} <= {"FRONT", "TOP"} and (declared or "").lower() in ("bonnet_windshield", "front"):
            return True
        return False

    def _detect_aligned_structural_damages(
        self,
        img_in: np.ndarray,
        prep_in: np.ndarray,
        prep_out: np.ndarray,
        crop_box: Dict[str, int],
        angle: str,
        already_flagged: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Aligned differential structural deformation detector across the cropped vehicle ROI.
        Uses gradient surge + edge fracture increase + structural mismatch as combined cues
        so severe dents, crushed panels, broken lights, or deep scrapes absent from single-frame
        models are never silently misclassified as NO NEW DAMAGE DETECTED.
        """
        h, w = prep_in.shape[:2]
        g_in = cv2.cvtColor(prep_in, cv2.COLOR_BGR2GRAY)
        g_out = cv2.cvtColor(prep_out, cv2.COLOR_BGR2GRAY)

        gx_in = cv2.Sobel(g_in, cv2.CV_32F, 1, 0, ksize=3)
        gy_in = cv2.Sobel(g_in, cv2.CV_32F, 0, 1, ksize=3)
        gx_out = cv2.Sobel(g_out, cv2.CV_32F, 1, 0, ksize=3)
        gy_out = cv2.Sobel(g_out, cv2.CV_32F, 0, 1, ksize=3)

        mag_in = cv2.magnitude(gx_in, gy_in)
        mag_out = cv2.magnitude(gx_out, gy_out)
        # Positive structural disruption increase in EXIT relative to ENTRY
        mag_surge = np.maximum(0.0, mag_out - (mag_in * 1.15))

        e_in = cv2.Canny(g_in, 75, 175).astype(np.float32) / 255.0
        e_out = cv2.Canny(g_out, 75, 175).astype(np.float32) / 255.0
        edge_surge = np.maximum(0.0, e_out - e_in)

        k_blur = max(11, int(min(h, w) * 0.05) | 1)
        local_mag_delta = cv2.GaussianBlur(mag_surge, (k_blur, k_blur), 0)
        local_edge_delta = cv2.GaussianBlur(edge_surge, (k_blur, k_blur), 0)

        # Restrict evaluation to cropped vehicle ROI (exclude background edges)
        mask_roi = np.zeros((h, w), dtype=np.uint8)
        vx1 = max(2, int(crop_box["x"]))
        vy1 = max(2, int(crop_box["y"]))
        vx2 = min(w - 2, int(crop_box["x"] + crop_box["w"]))
        vy2 = min(h - 2, int(crop_box["y"] + crop_box["h"]))
        if vx2 <= vx1 or vy2 <= vy1:
            return []
        mask_roi[vy1:vy2, vx1:vx2] = 1

        # Flag genuine clustered structural fracture / deformation zones
        anomaly = ((local_mag_delta > 28.0) & (local_edge_delta > 0.045) & (mask_roi == 1)).astype(np.uint8) * 255
        k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (max(9, int(w * 0.04) | 1), max(9, int(h * 0.04) | 1)))
        closed = cv2.morphologyEx(anomaly, cv2.MORPH_CLOSE, k_close)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        roi_area = float(max(1, (vx2 - vx1) * (vy2 - vy1)))
        min_area = max(140.0, roi_area * 0.0025)
        max_area = roi_area * 0.45
        hsv_out = cv2.cvtColor(prep_out, cv2.COLOR_BGR2HSV)
        findings: List[Dict[str, Any]] = []

        for cnt in contours:
            area = float(cv2.contourArea(cnt))
            if not (min_area <= area <= max_area):
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            box = {"x": int(x), "y": int(y), "w": int(bw), "h": int(bh)}
            if any(self._box_iou(box, prev.get("aligned_bounding_box") or prev["bounding_box"]) >= 0.20 for prev in already_flagged):
                continue

            patch_edge_delta = self._patch_structural_delta(prep_in, prep_out, box)
            patch_mag_mean = float(np.mean(local_mag_delta[y:y + bh, x:x + bw]))
            # Supporting patch SSIM (structural contrast) check
            gi = g_in[y:y + bh, x:x + bw].astype(np.float32)
            go = g_out[y:y + bh, x:x + bw].astype(np.float32)
            std_sum = float(np.std(gi)) + float(np.std(go)) + 1e-3
            corr = float(np.corrcoef(gi.ravel(), go.ravel())[0, 1]) if gi.size > 4 and np.std(gi) > 1e-3 and np.std(go) > 1e-3 else 0.0
            if np.isnan(corr):
                corr = 0.0
            patch_ssim_drop = max(0.0, 1.0 - max(0.0, corr))

            if patch_edge_delta < 0.035 or patch_mag_mean < 26.0 or (patch_ssim_drop < 0.25 and std_sum < 45.0):
                continue

            edge_density = float(np.count_nonzero(e_out[y:y + bh, x:x + bw])) / float(max(1, bw * bh))
            sat_mean = float(np.mean(hsv_out[y:y + bh, x:x + bw, 1]))
            dtype = self.detector._classify_cv_region(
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
            conf = min(0.92, round(0.54 + min(0.22, patch_edge_delta * 1.4) + min(0.16, patch_ssim_drop * 0.25), 3))
            area_ratio = area / roi_area
            severity = "minor" if area_ratio < 0.03 else ("moderate" if area_ratio < 0.14 else "severe")
            findings.append({
                "damage_type": dtype,
                "severity": severity,
                "confidence_score": conf,
                "bounding_box": box,
                "aligned_bounding_box": box,
                "damage_coordinates": VehicleDamageDetector._normalized_coords(x, y, bw, bh, w, h),
                "is_new_damage": True,
                "classification_status": CLASSIFICATION_NEW,
                "comparison_reason": (
                    f"Aligned structural deformation detected ({dtype.replace('_', ' ')}; "
                    f"edge_delta={patch_edge_delta:.2f}, structural_shift={patch_ssim_drop:.2f})."
                ),
            })

        if findings:
            findings = self.part_localizer.localize_damages(img_in, findings, angle=angle)
        return sorted(findings, key=lambda d: d["confidence_score"], reverse=True)[:5]

    def compare_checkin_checkout(
        self,
        checkin_img_path: str,
        checkout_img_path: str,
        ticket_id: int,
        angle: str = "front",
    ) -> Dict[str, Any]:
        """
        Compares ENTRY vs aligned & lighting-normalized EXIT photographs for one camera angle.
        Never automatically returns NO NEW DAMAGE DETECTED when images fail validation,
        angles/frames mismatch, alignment fails on cluttered photos, or detection errors occur.
        """
        img_in = cv2.imread(checkin_img_path)
        img_out = cv2.imread(checkout_img_path)
        if img_in is None or img_out is None:
            raise ValueError("One or both vehicle inspection images could not be read.")

        h_in, w_in = img_in.shape[:2]
        h_out, w_out = img_out.shape[:2]

        # Run full detection + image validation on both frames independently
        det_in = self.detector.detect_with_validation(checkin_img_path, angle=angle)
        det_out = self.detector.detect_with_validation(checkout_img_path, angle=angle)
        checkin_damages = det_in["damages"]
        checkout_damages = det_out["damages"]
        mode_in = det_in["detection_mode"]
        mode_out = det_out["detection_mode"]
        val_in = det_in["validation"]
        val_out = det_out["validation"]

        inconclusive_reasons: List[str] = []
        if det_in.get("detection_failed") or det_out.get("detection_failed"):
            inconclusive_reasons.append("AI damage detection service encountered a processing error.")

        for tag, val in (("ENTRY", val_in), ("EXIT", val_out)):
            if val.get("is_screen_photo"):
                inconclusive_reasons.append(f"{tag}: {'; '.join(val.get('warnings') or ['Screen/screenshot detected.'])}")
            elif val.get("quality_status") in ("unreadable", "low_resolution", "blurry", "too_dark", "overexposed"):
                inconclusive_reasons.append(f"{tag}: {'; '.join(val.get('warnings') or [val.get('quality_status')])}")
            elif not val.get("vehicle_detected"):
                inconclusive_reasons.append(f"{tag}: No clear vehicle detected / insufficient surface contrast.")

        est_in = val_in.get("estimated_angle", "UNKNOWN")
        est_out = val_out.get("estimated_angle", "UNKNOWN")
        angle_mismatch = not self._angles_compatible(est_in, est_out, angle)
        if angle_mismatch:
            inconclusive_reasons.append(
                f"Viewing angle mismatch detected (BEFORE={est_in} vs AFTER={est_out}); manual review required."
            )

        # Align cropped EXIT frame onto ENTRY frame
        aligned_out, matrix, alignment_quality, inlier_count, kp1_cnt, kp2_cnt = self.align_images(img_in, img_out)
        if kp1_cnt >= 24 and kp2_cnt >= 24 and alignment_quality != "homography_aligned":
            inconclusive_reasons.append(
                "Images could not be aligned geometrically (different viewpoint, framing, or severe mismatch)."
            )

        prep_in = VehicleDamageDetector.preprocess_image(img_in)
        prep_out = self._match_illumination(img_in, aligned_out)

        # Structural similarity computed ONLY as a supporting signal on normalized gradients
        g_in = cv2.cvtColor(prep_in, cv2.COLOR_BGR2GRAY)
        g_out = cv2.cvtColor(prep_out, cv2.COLOR_BGR2GRAY)
        grad_in = cv2.Laplacian(g_in, cv2.CV_32F)
        grad_out = cv2.Laplacian(g_out, cv2.CV_32F)
        grad_diff = float(np.mean(np.abs(grad_in - grad_out)))
        ssim_approx = round(float(max(0.0, min(1.0, 1.0 - (grad_diff / 45.0)))), 3)

        existing_findings: List[Dict[str, Any]] = []
        new_findings: List[Dict[str, Any]] = []
        uncertain_findings: List[Dict[str, Any]] = []

        matched_entry_indices = set()
        hard_unsuitable = bool(val_in.get("is_screen_photo") or val_out.get("is_screen_photo") or angle_mismatch)

        if not hard_unsuitable:
            for c_dmg in checkout_damages:
                proj_box = self._transform_bbox(c_dmg["bounding_box"], matrix, w_out, h_out, w_in, h_in)
                proj_coords = VehicleDamageDetector._normalized_coords(
                    proj_box["x"], proj_box["y"], proj_box["w"], proj_box["h"], w_in, h_in
                )
                c_part = c_dmg.get("vehicle_part")
                matched_idx = None
                for idx, p_dmg in enumerate(checkin_damages):
                    pb = p_dmg["bounding_box"]
                    iou = self._box_iou(proj_box, pb)
                    pc = p_dmg.get("damage_coordinates", {})
                    dist = math.hypot(
                        proj_coords["x_center"] - float(pc.get("x_center", 0.5)),
                        proj_coords["y_center"] - float(pc.get("y_center", 0.5)),
                    )
                    same_part = (c_part and p_dmg.get("vehicle_part") == c_part)
                    if iou >= 0.20 or (same_part and dist <= 0.14) or dist <= 0.08:
                        matched_idx = idx
                        break

                item = dict(c_dmg)
                item["aligned_bounding_box"] = proj_box
                item["damage_coordinates"] = proj_coords

                if matched_idx is not None:
                    matched_entry_indices.add(matched_idx)
                    item["is_new_damage"] = False
                    item["classification_status"] = CLASSIFICATION_EXISTING
                    item["comparison_reason"] = f"Matched pre-existing ENTRY finding on {item.get('part_display') or c_part}."
                    existing_findings.append(item)
                    continue

                edge_delta = self._patch_structural_delta(prep_in, prep_out, proj_box)
                conf = float(c_dmg.get("confidence_score", 0.5))

                # High-confidence AI detector finding or confirmed structural delta -> NEW DAMAGE DETECTED
                if conf >= 0.55 and (edge_delta >= 0.010 or conf >= 0.72):
                    item["is_new_damage"] = True
                    item["classification_status"] = CLASSIFICATION_NEW
                    item["comparison_reason"] = (
                        f"New {item['damage_type'].replace('_', ' ')} detected on {item.get('part_display') or c_part} "
                        f"(absent in BEFORE photograph)."
                    )
                    new_findings.append(item)
                else:
                    item["is_new_damage"] = False
                    item["classification_status"] = CLASSIFICATION_INCONCLUSIVE
                    item["comparison_reason"] = "Low confidence or small structural delta; manual verification requested."
                    uncertain_findings.append(item)

            # Secondary aligned deformation check when homography alignment locked cleanly
            if alignment_quality == "homography_aligned" and not inconclusive_reasons:
                aligned_new = self._detect_aligned_structural_damages(
                    img_in=img_in,
                    prep_in=prep_in,
                    prep_out=prep_out,
                    crop_box=val_in["crop_box"],
                    angle=angle,
                    already_flagged=new_findings + existing_findings + uncertain_findings,
                )
                for an in aligned_new:
                    an_part = an.get("vehicle_part")
                    an_box = an["bounding_box"]
                    if any(
                        self._box_iou(an_box, p_dmg["bounding_box"]) >= 0.20
                        or (an_part and p_dmg.get("vehicle_part") == an_part)
                        for p_dmg in checkin_damages
                    ):
                        continue
                    new_findings.append(an)

        # Include unmatched ENTRY findings cleanly as PRE-EXISTING DAMAGE
        for idx, p_dmg in enumerate(checkin_damages):
            if idx not in matched_entry_indices:
                p_copy = dict(p_dmg)
                p_copy["is_new_damage"] = False
                p_copy["classification_status"] = CLASSIFICATION_EXISTING
                p_copy["comparison_reason"] = "Pre-existing BEFORE damage documented prior to parking."
                existing_findings.append(p_copy)

        # Final 4-category decision logic (never turns inconclusive/unsuitable into NO NEW DAMAGE DETECTED)
        if not hard_unsuitable and len(new_findings) > 0:
            overall_class = CLASSIFICATION_NEW
            status_flag = "NEW_DAMAGE_DETECTED"
        elif len(inconclusive_reasons) > 0 or len(uncertain_findings) > 0:
            overall_class = CLASSIFICATION_INCONCLUSIVE
            status_flag = "INCONCLUSIVE_MANUAL_REVIEW"
        elif len(existing_findings) > 0:
            overall_class = CLASSIFICATION_EXISTING
            status_flag = "PRE_EXISTING_DAMAGE"
        else:
            overall_class = CLASSIFICATION_NO_NEW
            status_flag = "NO_NEW_DAMAGE_DETECTED"

        # Composite visual comparison card
        composite = np.zeros((h_in + 66, (w_in * 2) + 20, 3), dtype=np.uint8)
        composite[:] = (15, 23, 42)
        composite[56:56 + h_in, 10:10 + w_in] = img_in
        composite[56:56 + h_in, 10 + w_in + 10:10 + (w_in * 2) + 10] = aligned_out

        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(composite, f"BEFORE ({est_in})", (18, 36), font, 0.62, (56, 189, 248), 2, cv2.LINE_AA)
        hdr_col = (0, 0, 255) if new_findings else ((0, 215, 255) if inconclusive_reasons else (16, 185, 129))
        cv2.putText(composite, f"AFTER ({overall_class[:22]})", (w_in + 26, 36), font, 0.58, hdr_col, 2, cv2.LINE_AA)

        for ex in existing_findings:
            eb = ex.get("aligned_bounding_box") or ex["bounding_box"]
            ex_x = 10 + w_in + 10 + eb["x"]
            ex_y = 56 + eb["y"]
            cv2.rectangle(composite, (ex_x, ex_y), (ex_x + eb["w"], ex_y + eb["h"]), (0, 165, 255), 2)

        for unc in uncertain_findings:
            ub = unc.get("aligned_bounding_box") or unc["bounding_box"]
            ux = 10 + w_in + 10 + ub["x"]
            uy = 56 + ub["y"]
            cv2.rectangle(composite, (ux, uy), (ux + ub["w"], uy + ub["h"]), (0, 215, 255), 2)

        for nd in new_findings:
            nb = nd.get("aligned_bounding_box") or nd["bounding_box"]
            nx = 10 + w_in + 10 + nb["x"]
            ny = 56 + nb["y"]
            cv2.rectangle(composite, (nx, ny), (nx + nb["w"], ny + nb["h"]), (0, 0, 255), 3)
            lbl = f"NEW {nd.get('part_display') or nd.get('vehicle_part', '')}: {nd['damage_type']}".strip()
            cv2.putText(composite, lbl[:34], (nx, max(68, ny - 6)), font, 0.45, (0, 0, 255), 2, cv2.LINE_AA)

        out_dir = Path("static/inspections")
        out_dir.mkdir(parents=True, exist_ok=True)
        comparison_filename = f"comparison_ticket_{ticket_id}_{angle}.jpg"
        cv2.imwrite(str(out_dir / comparison_filename), composite)

        return {
            "ticket_id": ticket_id,
            "angle": angle,
            "estimated_entry_angle": est_in,
            "estimated_exit_angle": est_out,
            "angle_mismatch": angle_mismatch,
            "overall_classification": overall_class,
            "status": status_flag,
            "alignment_quality": alignment_quality,
            "inlier_count": inlier_count,
            "quality_notes": inconclusive_reasons,
            "detection_mode": mode_out if mode_out == mode_in else f"{mode_in}+{mode_out}",
            "roboflow_api_active": "ROBOFLOW_API" in (mode_in, mode_out),
            "pre_existing_damages": existing_findings,
            "checkout_damages": checkout_damages,
            "new_damages_detected": new_findings,
            "uncertain_findings": uncertain_findings,
            "total_new_damages": len(new_findings),
            "structural_similarity_score": ssim_approx,
            "comparison_image_url": f"/static/inspections/{comparison_filename}",
        }
