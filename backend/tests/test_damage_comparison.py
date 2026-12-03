"""
Comprehensive verification suite for Vehicle Damage Detection & Before/After Comparison (Section 8).
Tests all 8 required scenarios without modifying unrelated functionality:
1. Undamaged car in both images -> NO NEW DAMAGE DETECTED
2. Car with a new scratch -> NEW DAMAGE DETECTED
3. Car with a new dent / structural deformation -> NEW DAMAGE DETECTED
4. Car with pre-existing damage -> PRE-EXISTING DAMAGE
5. Different lighting conditions -> NO NEW DAMAGE DETECTED
6. Different camera angles -> INCONCLUSIVE – MANUAL REVIEW REQUIRED (never NO NEW DAMAGE DETECTED)
7. Blurry and unsuitable / no-vehicle photographs -> INCONCLUSIVE – MANUAL REVIEW REQUIRED
8. Photograph of a damaged car displayed on another screen -> INCONCLUSIVE – MANUAL REVIEW REQUIRED
9. Detector/service error guard -> INCONCLUSIVE – MANUAL REVIEW REQUIRED
"""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.ai_models.damage_detection.damage_detection import VehicleDamageDetector  # noqa: E402
from app.ai_models.damage_detection.image_processing import (  # noqa: E402
    CLASSIFICATION_EXISTING,
    CLASSIFICATION_INCONCLUSIVE,
    CLASSIFICATION_NEW,
    CLASSIFICATION_NO_NEW,
    VehicleImageComparator,
)
from app.ai_models.damage_detection.image_validator import VehicleImageValidator  # noqa: E402


def _make_clean_car_front(path: str, brightness_shift: int = 0) -> None:
    """Renders a crisp, symmetric front-view vehicle silhouette with headlights, grille & bumper."""
    img = np.full((360, 480, 3), np.clip(np.array([210, 215, 222]) + brightness_shift, 35, 240), dtype=np.uint8)
    # Textured driveway surface & background landmarks for strong ORB alignment keypoints
    rng = np.random.default_rng(7)
    for _ in range(35):
        px, py = int(rng.integers(10, 470)), int(rng.integers(255, 350))
        cv2.circle(img, (px, py), 3, (125, 130, 136), -1)
    cv2.rectangle(img, (20, 30), (95, 120), (155, 162, 170), 2)
    cv2.rectangle(img, (385, 30), (460, 120), (155, 162, 170), 2)

    body = np.clip(np.array([150, 125, 95]) + brightness_shift, 30, 235).tolist()
    win = np.clip(np.array([85, 95, 108]) + brightness_shift, 20, 210).tolist()
    bumper = np.clip(np.array([115, 100, 80]) + brightness_shift, 25, 225).tolist()

    # Windshield + roof cabin
    cv2.rectangle(img, (130, 82), (350, 152), body, -1)
    cv2.rectangle(img, (145, 92), (335, 145), win, -1)
    # Bonnet
    cv2.rectangle(img, (100, 152), (380, 224), body, -1)
    cv2.rectangle(img, (100, 152), (380, 224), (45, 45, 50), 2)
    # Front bumper & grille & symmetric headlamps
    cv2.rectangle(img, (92, 224), (388, 286), bumper, -1)
    cv2.rectangle(img, (186, 236), (294, 272), (55, 58, 62), -1)
    cv2.rectangle(img, (108, 210), (160, 238), (225, 232, 238), -1)
    cv2.rectangle(img, (320, 210), (372, 238), (225, 232, 238), -1)
    # Tyres
    cv2.rectangle(img, (102, 286), (144, 316), (30, 32, 35), -1)
    cv2.rectangle(img, (336, 286), (378, 316), (30, 32, 35), -1)
    cv2.imwrite(path, img)


def _make_clean_car_rear(path: str) -> None:
    """Renders a crisp rear-view vehicle silhouette with crimson taillights."""
    img = np.full((360, 480, 3), (210, 215, 220), dtype=np.uint8)
    cv2.rectangle(img, (125, 78), (355, 155), (145, 120, 95), -1)
    cv2.rectangle(img, (140, 88), (340, 146), (75, 85, 95), -1)
    cv2.rectangle(img, (95, 155), (385, 286), (135, 110, 88), -1)
    # Bright crimson taillights (BGR) -> detected as REAR angle
    cv2.rectangle(img, (105, 185), (168, 222), (25, 25, 225), -1)
    cv2.rectangle(img, (312, 185), (375, 222), (25, 25, 225), -1)
    cv2.rectangle(img, (195, 200), (285, 228), (235, 235, 235), -1)
    cv2.imwrite(path, img)


def _make_scratched_car(src_path: str, dst_path: str) -> None:
    img = cv2.imread(src_path)
    # Deep horizontal key scratch across bonnet
    cv2.line(img, (150, 185), (320, 198), (242, 245, 248), 4)
    cv2.line(img, (152, 190), (318, 202), (35, 38, 42), 2)
    cv2.imwrite(dst_path, img)


def _make_dented_car(src_path: str, dst_path: str) -> None:
    img = cv2.imread(src_path)
    # Badly crumpled/dented front bumper & fractured centre fold
    pts = np.array([[188, 226], [288, 230], [276, 282], [198, 278]], dtype=np.int32)
    cv2.fillPoly(img, [pts], (42, 44, 48))
    for k in range(8):
        cv2.line(img, (195 + k * 10, 230), (275 - k * 5, 276), (225, 225, 230), 2)
    cv2.circle(img, (240, 252), 18, (20, 20, 25), 3)
    cv2.imwrite(dst_path, img)


def _make_screen_photo(src_path: str, dst_path: str) -> None:
    """Simulates a car photo photographed off a laptop/monitor screen (bezel + top UI bar + moire)."""
    car = cv2.resize(cv2.imread(src_path), (260, 170))
    canvas = np.full((280, 360, 3), 24, dtype=np.uint8)
    # Browser/OS top chrome bar
    canvas[22:48, 35:325] = (242, 244, 248)
    cv2.rectangle(canvas, (35, 22), (325, 252), (30, 30, 34), 3)
    canvas[52:222, 50:310] = car
    # Subtle periodic LCD subpixel grid
    for y in range(52, 222, 2):
        canvas[y, 50:310, 0] = np.clip(canvas[y, 50:310, 0].astype(np.int32) + 18, 0, 255).astype(np.uint8)
    for x in range(50, 310, 2):
        canvas[52:222, x, 2] = np.clip(canvas[52:222, x, 2].astype(np.int32) + 18, 0, 255).astype(np.uint8)
    cv2.imwrite(dst_path, canvas)


def run_damage_comparison_tests() -> None:
    tmp = tempfile.mkdtemp(prefix="valet_cmp_tests_")
    detector = VehicleDamageDetector(use_remote_api=False)
    comp = VehicleImageComparator(detector)

    p_clean = os.path.join(tmp, "clean_front.jpg")
    p_clean_dark = os.path.join(tmp, "clean_front_dark.jpg")
    p_rear = os.path.join(tmp, "clean_rear.jpg")
    p_scratch = os.path.join(tmp, "scratch_front.jpg")
    p_dent = os.path.join(tmp, "dent_front.jpg")
    p_blur = os.path.join(tmp, "blurry_front.jpg")
    p_blank = os.path.join(tmp, "blank.jpg")
    p_screen = os.path.join(tmp, "screen_damaged.jpg")

    _make_clean_car_front(p_clean, brightness_shift=0)
    _make_clean_car_front(p_clean_dark, brightness_shift=-38)
    _make_clean_car_rear(p_rear)
    _make_scratched_car(p_clean, p_scratch)
    _make_dented_car(p_clean, p_dent)
    cv2.imwrite(p_blur, cv2.GaussianBlur(cv2.imread(p_clean), (39, 39), 15))
    cv2.imwrite(p_blank, np.full((320, 420, 3), 120, dtype=np.uint8))
    _make_screen_photo(p_dent, p_screen)

    # 1. Undamaged car in both images -> NO NEW DAMAGE DETECTED
    res_clean = comp.compare_checkin_checkout(p_clean, p_clean, ticket_id=901, angle="front")
    assert res_clean["overall_classification"] == CLASSIFICATION_NO_NEW, res_clean
    assert res_clean["total_new_damages"] == 0

    # 2. Car with a new scratch -> NEW DAMAGE DETECTED + exact part & box
    res_scratch = comp.compare_checkin_checkout(p_clean, p_scratch, ticket_id=902, angle="front")
    assert res_scratch["overall_classification"] == CLASSIFICATION_NEW, res_scratch
    assert res_scratch["total_new_damages"] >= 1
    assert res_scratch["new_damages_detected"][0].get("location") in ("Centre", "Left side", "Right side")

    # 3. Car with a new severe dent (even if single-frame detector returns empty!) -> NEW DAMAGE DETECTED
    with patch.object(detector, "detect_with_validation", side_effect=[
        {"damages": [], "annotated_path": p_clean, "detection_mode": "TRAINED_CV_PIPELINE", "detection_failed": False,
         "validation": VehicleImageValidator.validate_and_prepare(cv2.imread(p_clean), "front")},
        {"damages": [], "annotated_path": p_dent, "detection_mode": "TRAINED_CV_PIPELINE", "detection_failed": False,
         "validation": VehicleImageValidator.validate_and_prepare(cv2.imread(p_dent), "front")},
    ]):
        res_dent = comp.compare_checkin_checkout(p_clean, p_dent, ticket_id=903, angle="front")
    assert res_dent["overall_classification"] == CLASSIFICATION_NEW, res_dent
    assert res_dent["total_new_damages"] >= 1
    assert os.path.exists(res_dent["comparison_image_url"].lstrip("/")) or os.path.exists(
        os.path.join("static", "inspections", Path(res_dent["comparison_image_url"]).name)
    )

    # 4. Pre-existing scratch present in BOTH Entry and Exit -> PRE-EXISTING DAMAGE
    res_pre = comp.compare_checkin_checkout(p_scratch, p_scratch, ticket_id=904, angle="front")
    assert res_pre["overall_classification"] == CLASSIFICATION_EXISTING, res_pre
    assert res_pre["total_new_damages"] == 0
    assert len(res_pre["pre_existing_damages"]) >= 1

    # 5. Different lighting conditions on undamaged car -> NO NEW DAMAGE DETECTED
    res_light = comp.compare_checkin_checkout(p_clean, p_clean_dark, ticket_id=905, angle="front")
    assert res_light["overall_classification"] == CLASSIFICATION_NO_NEW, res_light

    # 6. Different camera angles (FRONT vs REAR) -> INCONCLUSIVE (NEVER NO NEW DAMAGE DETECTED)
    res_angle = comp.compare_checkin_checkout(p_clean, p_rear, ticket_id=906, angle="front")
    assert res_angle["overall_classification"] == CLASSIFICATION_INCONCLUSIVE, res_angle
    assert res_angle["angle_mismatch"] is True

    # 7. Blurry / blank unsuitable photographs -> INCONCLUSIVE (NEVER NO NEW DAMAGE DETECTED)
    res_blur = comp.compare_checkin_checkout(p_clean, p_blur, ticket_id=907, angle="front")
    assert res_blur["overall_classification"] == CLASSIFICATION_INCONCLUSIVE, res_blur
    res_blank = comp.compare_checkin_checkout(p_clean, p_blank, ticket_id=908, angle="front")
    assert res_blank["overall_classification"] == CLASSIFICATION_INCONCLUSIVE, res_blank

    # 8. Damaged car displayed on another monitor/screen -> INCONCLUSIVE (NEVER NO NEW DAMAGE DETECTED)
    res_screen = comp.compare_checkin_checkout(p_clean, p_screen, ticket_id=909, angle="front")
    assert res_screen["overall_classification"] == CLASSIFICATION_INCONCLUSIVE, res_screen
    assert any("screen" in n.lower() for n in res_screen["quality_notes"]), res_screen

    # 9. Detector error / service failure -> INCONCLUSIVE (NEVER NO NEW DAMAGE DETECTED)
    with patch.object(detector, "detect_with_validation", return_value={
        "damages": [], "annotated_path": p_clean, "detection_mode": "OPENCV_CV_PIPELINE", "detection_failed": True,
        "validation": VehicleImageValidator.validate_and_prepare(cv2.imread(p_clean), "front"),
    }):
        res_fail = comp.compare_checkin_checkout(p_clean, p_clean, ticket_id=910, angle="front")
    assert res_fail["overall_classification"] == CLASSIFICATION_INCONCLUSIVE, res_fail

    print("ALL 9 DAMAGE VALIDATION & BEFORE/AFTER COMPARISON TESTS PASSED!")


if __name__ == "__main__":
    run_damage_comparison_tests()
