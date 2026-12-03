import math
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import cv2
import numpy as np

from app.ai_models.damage_detection.damage_detection import VehicleDamageDetector
from app.ai_models.damage_detection.part_localization import VehiclePartLocalizer

CLASSIFICATION_EXISTING = "EXISTING DAMAGE"
CLASSIFICATION_POSSIBLE_NEW = "POSSIBLE NEW DAMAGE"
CLASSIFICATION_NO_NEW = "NO NEW DAMAGE DETECTED"
CLASSIFICATION_UNCERTAIN = "UNCERTAIN / NEEDS MANUAL REVIEW"


class VehicleImageComparator:
    """
    Phase 4: Illumination-robust, perspective-aligned Entry vs Exit vehicle comparison engine.
    - Checks photo blur / brightness quality on both Entry and Exit frames.
    - Aligns Exit -> Entry with ORB + RANSAC homography and compensates lighting/shadow shifts (CLAHE + L-channel gain matching).
    - Maps Exit damage boxes into Entry coordinates and matches against Entry detections + local structural gradient deltas
      so lighting, shadows, reflections, dust, or camera shift are NOT misclassified as new damage.
    - Outputs 4 clear classifications:
      EXISTING DAMAGE | POSSIBLE NEW DAMAGE | NO NEW DAMAGE DETECTED | UNCERTAIN / NEEDS MANUAL REVIEW
    """

    def __init__(self, detector: Optional[VehicleDamageDetector] = None):
        self.detector = detector or VehicleDamageDetector()
        self.part_localizer = getattr(self.detector, "part_localizer", VehiclePartLocalizer())

    @staticmethod
    def _assess_pair_quality(img_in: np.ndarray, img_out: np.ndarray) -> Tuple[bool, List[str]]:
        notes: List[str] = []
        needs_manual = False
        for tag, img in (("ENTRY", img_in), ("EXIT", img_out)):
            h, w = img.shape[:2]
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            lap = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            bright = float(np.mean(hsv[:, :, 2]))
            if lap < 16.0 and min(h, w) >= 240:
                needs_manual = True
                notes.append(f"{tag} photograph is blurry (sharpness={lap:.1f}); manual check recommended.")
            if bright < 30.0 or bright > 242.0:
                needs_manual = True
                notes.append(f"{tag} photograph has extreme lighting/glare (brightness={bright:.0f}).")
        return needs_manual, notes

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
    ) -> Tuple[np.ndarray, Optional[np.ndarray], str, int]:
        """
        Aligns query (EXIT) frame to base (ENTRY) frame via ORB + RANSAC Homography.
        Returns (aligned_img, homography_matrix, alignment_quality, inlier_count).
        """
        h, w = base_img.shape[:2]
        resized_query = cv2.resize(query_img, (w, h))
        try:
            g1 = cv2.cvtColor(base_img, cv2.COLOR_BGR2GRAY)
            g2 = cv2.cvtColor(resized_query, cv2.COLOR_BGR2GRAY)
            orb = cv2.ORB_create(800)
            kp1, des1 = orb.detectAndCompute(g1, None)
            kp2, des2 = orb.detectAndCompute(g2, None)

            if des1 is None or des2 is None or len(kp1) < 8 or len(kp2) < 8:
                return resized_query, None, "direct_resize", 0

            bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
            matches = sorted(bf.match(des2, des1), key=lambda m: m.distance)
            good = matches[:min(len(matches), 60)]
            if len(good) >= 10:
                src_pts = np.float32([kp2[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
                dst_pts = np.float32([kp1[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
                matrix, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
                inliers = int(mask.ravel().sum()) if mask is not None else 0
                if matrix is not None and inliers >= 8:
                    aligned = cv2.warpPerspective(resized_query, matrix, (w, h))
                    return aligned, matrix, "homography_aligned", inliers
        except Exception as exc:
            print(f"[IMAGE ALIGNMENT NOTICE] Homography fallback: {exc}")

        return resized_query, None, "direct_resize", 0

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

    def compare_checkin_checkout(
        self,
        checkin_img_path: str,
        checkout_img_path: str,
        ticket_id: int,
        angle: str = "front",
    ) -> Dict[str, Any]:
        """
        Compares ENTRY vs aligned & lighting-normalized EXIT photographs for one camera angle.
        Does NOT mark simple pixel differences or existing damage as new damage.
        """
        img_in = cv2.imread(checkin_img_path)
        img_out = cv2.imread(checkout_img_path)
        if img_in is None or img_out is None:
            raise ValueError("One or both vehicle inspection images could not be read.")

        h_in, w_in = img_in.shape[:2]
        h_out, w_out = img_out.shape[:2]

        quality_uncertain, quality_notes = self._assess_pair_quality(img_in, img_out)
        aligned_out, matrix, alignment_quality, inlier_count = self.align_images(img_in, img_out)

        prep_in = VehicleDamageDetector.preprocess_image(img_in)
        prep_out = self._match_illumination(img_in, aligned_out)

        # Detect damages on ENTRY & EXIT
        checkin_damages, _, mode_in = self.detector.detect_damages(checkin_img_path, angle=angle)
        checkout_damages, _, mode_out = self.detector.detect_damages(checkout_img_path, angle=angle)

        # Structural similarity computed on illumination-normalized LAB L-channel gradients
        g_in = cv2.cvtColor(prep_in, cv2.COLOR_BGR2GRAY)
        g_out = cv2.cvtColor(prep_out, cv2.COLOR_BGR2GRAY)
        grad_in = cv2.Laplacian(g_in, cv2.CV_32F)
        grad_out = cv2.Laplacian(g_out, cv2.CV_32F)
        grad_diff = float(np.mean(np.abs(grad_in - grad_out)))
        ssim_approx = round(float(max(0.0, min(1.0, 1.0 - (grad_diff / 45.0)))), 3)

        existing_findings: List[Dict[str, Any]] = []
        new_findings: List[Dict[str, Any]] = []
        uncertain_findings: List[Dict[str, Any]] = []

        # Track which ENTRY findings matched cleanly
        matched_entry_indices = set()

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
                item["comparison_reason"] = f"Matched pre-existing ENTRY finding on {c_part}."
                existing_findings.append(item)
                continue

            # Not directly paired by box overlap -> check local edge/structural change in aligned ENTRY patch
            edge_delta = self._patch_structural_delta(prep_in, prep_out, proj_box)
            conf = float(c_dmg.get("confidence_score", 0.5))

            if quality_uncertain or conf < 0.52 or edge_delta < 0.015:
                item["is_new_damage"] = False
                item["classification_status"] = CLASSIFICATION_UNCERTAIN
                item["comparison_reason"] = (
                    "Lighting/quality variation or small structural edge delta; manual verification recommended."
                )
                uncertain_findings.append(item)
            else:
                item["is_new_damage"] = True
                item["classification_status"] = CLASSIFICATION_POSSIBLE_NEW
                item["comparison_reason"] = f"New visual anomaly on {c_part} (absent in aligned ENTRY photograph)."
                new_findings.append(item)

        # Include ENTRY findings that remained on Entry inspection (mark unchanged)
        for idx, p_dmg in enumerate(checkin_damages):
            p_copy = dict(p_dmg)
            p_copy["is_new_damage"] = False
            p_copy["classification_status"] = CLASSIFICATION_EXISTING
            if idx not in matched_entry_indices:
                p_copy["comparison_reason"] = "Pre-existing ENTRY damage documented prior to parking."
                existing_findings.append(p_copy)

        if len(new_findings) > 0:
            overall_class = CLASSIFICATION_POSSIBLE_NEW
            status_flag = "POSSIBLE_NEW_DAMAGE"
        elif len(uncertain_findings) > 0 or quality_uncertain:
            overall_class = CLASSIFICATION_UNCERTAIN
            status_flag = "UNCERTAIN_NEEDS_REVIEW"
        elif len(existing_findings) > 0:
            overall_class = CLASSIFICATION_EXISTING
            status_flag = "EXISTING_DAMAGE_ONLY"
        else:
            overall_class = CLASSIFICATION_NO_NEW
            status_flag = "NO_NEW_DAMAGE_DETECTED"

        # Composite visual inspection card
        composite = np.zeros((h_in + 66, (w_in * 2) + 20, 3), dtype=np.uint8)
        composite[:] = (15, 23, 42)
        composite[56:56 + h_in, 10:10 + w_in] = img_in
        composite[56:56 + h_in, 10 + w_in + 10:10 + (w_in * 2) + 10] = aligned_out

        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(composite, f"ENTRY ({angle.upper()})", (18, 36), font, 0.65, (56, 189, 248), 2, cv2.LINE_AA)
        cv2.putText(composite, f"EXIT ({overall_class[:22]})", (w_in + 26, 36), font, 0.65, (16, 185, 129), 2, cv2.LINE_AA)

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
            lbl = f"NEW {nd.get('vehicle_part', '')}: {nd['damage_type']}".strip()
            cv2.putText(composite, lbl[:32], (nx, max(68, ny - 6)), font, 0.45, (0, 0, 255), 2, cv2.LINE_AA)

        out_dir = Path("static/inspections")
        out_dir.mkdir(parents=True, exist_ok=True)
        comparison_filename = f"comparison_ticket_{ticket_id}_{angle}.jpg"
        cv2.imwrite(str(out_dir / comparison_filename), composite)

        return {
            "ticket_id": ticket_id,
            "angle": angle,
            "overall_classification": overall_class,
            "status": status_flag,
            "alignment_quality": alignment_quality,
            "inlier_count": inlier_count,
            "quality_notes": quality_notes,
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
