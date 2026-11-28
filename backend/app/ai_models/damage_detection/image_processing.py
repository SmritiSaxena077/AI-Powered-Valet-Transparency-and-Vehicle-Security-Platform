import os
import cv2
import numpy as np
from pathlib import Path
from typing import Dict, Any, List, Tuple
from app.ai_models.damage_detection.damage_detection import VehicleDamageDetector

class VehicleImageComparator:
    """
    Compares vehicle images captured during Check-in vs Check-out:
    - Performs feature alignment (ORB + Homography)
    - Calculates structural pixel deviation
    - Automatically isolates NEW damage introduced while under valet custody
    - Generates a side-by-side comparative inspection card
    """

    def __init__(self, detector: VehicleDamageDetector = None):
        self.detector = detector or VehicleDamageDetector()

    def align_images(self, base_img: np.ndarray, query_img: np.ndarray) -> np.ndarray:
        """Aligns query image perspective to match the base check-in image."""
        try:
            orb = cv2.ORB_create(500)
            kp1, des1 = orb.detectAndCompute(base_img, None)
            kp2, des2 = orb.detectAndCompute(query_img, None)

            if des1 is None or des2 is None:
                return cv2.resize(query_img, (base_img.shape[1], base_img.shape[0]))

            bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
            matches = bf.match(des1, des2)
            matches = sorted(matches, key=lambda x: x.distance)

            if len(matches) > 10:
                src_pts = np.float32([kp1[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
                dst_pts = np.float32([kp2[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
                matrix, _ = cv2.findHomography(dst_pts, src_pts, cv2.RANSAC, 5.0)
                if matrix is not None:
                    h, w = base_img.shape[:2]
                    aligned = cv2.warpPerspective(query_img, matrix, (w, h))
                    return aligned
        except Exception as e:
            print(f"[IMAGE ALIGNMENT NOTICE] Could not homography-align: {e}. Fallback to direct resize.")
        
        return cv2.resize(query_img, (base_img.shape[1], base_img.shape[0]))

    def compare_checkin_checkout(
        self,
        checkin_img_path: str,
        checkout_img_path: str,
        ticket_id: int,
        angle: str = "front"
    ) -> Dict[str, Any]:
        """
        Executes complete check-in vs check-out comparison pipeline.
        Returns detailed report containing pre-existing damages, new damages, and diff composite image.
        """
        img_checkin = cv2.imread(checkin_img_path)
        img_checkout = cv2.imread(checkout_img_path)

        if img_checkin is None or img_checkout is None:
            raise ValueError("One or both vehicle inspection images could not be read.")

        # Align checkout image with checkin image
        aligned_checkout = self.align_images(img_checkin, img_checkout)

        # 1. Run detection on checkin
        checkin_damages, _, _ = self.detector.detect_damages(checkin_img_path)

        # 2. Run detection on checkout
        checkout_damages, _, _ = self.detector.detect_damages(checkout_img_path)

        # 3. Calculate structural difference
        gray_in = cv2.cvtColor(img_checkin, cv2.COLOR_BGR2GRAY)
        gray_out = cv2.cvtColor(aligned_checkout, cv2.COLOR_BGR2GRAY)

        # Difference computation
        diff = cv2.absdiff(gray_in, gray_out)
        blurred_diff = cv2.GaussianBlur(diff, (7, 7), 0)
        _, diff_thresh = cv2.threshold(blurred_diff, 45, 255, cv2.THRESH_BINARY)

        # Calculate structural similarity metric (0.0 to 1.0)
        non_zero = np.count_nonzero(diff_thresh)
        total_pixels = diff_thresh.size
        ssim_approx = max(0.0, 1.0 - (non_zero / (total_pixels * 0.3)))

        # 4. Classify damages: If a damage box in checkout overlaps < 30% with any checkin box, it's NEW!
        new_damages = []
        for c_dmg in checkout_damages:
            cb = c_dmg["bounding_box"]
            is_matched_preexisting = False
            for p_dmg in checkin_damages:
                pb = p_dmg["bounding_box"]
                # Compute Intersection over Union (IoU)
                ix1 = max(cb["x"], pb["x"])
                iy1 = max(cb["y"], pb["y"])
                ix2 = min(cb["x"] + cb["w"], pb["x"] + pb["w"])
                iy2 = min(cb["y"] + cb["h"], pb["y"] + pb["h"])
                if ix1 < ix2 and iy1 < iy2:
                    inter_area = (ix2 - ix1) * (iy2 - iy1)
                    union_area = (cb["w"] * cb["h"]) + (pb["w"] * pb["h"]) - inter_area
                    iou = inter_area / float(union_area) if union_area > 0 else 0
                    if iou > 0.25:
                        is_matched_preexisting = True
                        break
            
            if not is_matched_preexisting:
                c_dmg["is_new_damage"] = True
                new_damages.append(c_dmg)

        # 5. Create Side-by-Side Comparison Output
        h, w = img_checkin.shape[:2]
        composite = np.zeros((h + 60, (w * 2) + 20, 3), dtype=np.uint8)
        # Background dark slate
        composite[:] = (18, 24, 38)

        # Place Check-In on left
        composite[50:50+h, 10:10+w] = img_checkin
        # Place Check-Out on right
        composite[50:50+h, 10+w+10:10+(w*2)+10] = aligned_checkout

        # Annotate header
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(composite, "CHECK-IN INSPECTION (ORIGINAL)", (20, 35), font, 0.7, (0, 242, 254), 2)
        cv2.putText(composite, "CHECK-OUT INSPECTION (FINAL)", (w + 30, 35), font, 0.7, (0, 255, 128), 2)

        # Highlight new damages on the right side
        for nd in new_damages:
            nb = nd["bounding_box"]
            nx = 10 + w + 10 + nb["x"]
            ny = 50 + nb["y"]
            cv2.rectangle(composite, (nx, ny), (nx + nb["w"], ny + nb["h"]), (0, 0, 255), 3)
            cv2.putText(composite, f"NEW {nd['damage_type'].upper()}", (nx, ny - 6), font, 0.5, (0, 0, 255), 2)

        out_dir = Path("static/inspections")
        out_dir.mkdir(parents=True, exist_ok=True)
        comparison_filename = f"comparison_ticket_{ticket_id}_{angle}.jpg"
        comparison_path = str(out_dir / comparison_filename)
        cv2.imwrite(comparison_path, composite)

        status_flag = "NEW_DAMAGE_FLAGGED" if len(new_damages) > 0 else "CLEAN_RETURN"

        return {
            "ticket_id": ticket_id,
            "angle": angle,
            "pre_existing_damages": checkin_damages,
            "checkout_damages": checkout_damages,
            "new_damages_detected": new_damages,
            "total_new_damages": len(new_damages),
            "structural_similarity_score": round(float(ssim_approx), 3),
            "status": status_flag,
            "comparison_image_url": f"/static/inspections/{comparison_filename}"
        }
