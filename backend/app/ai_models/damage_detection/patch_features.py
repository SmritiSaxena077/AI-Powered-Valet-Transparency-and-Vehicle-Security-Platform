from typing import Dict
import cv2
import numpy as np


FEATURE_NAMES = (
    "x_center",
    "y_center",
    "w_norm",
    "h_norm",
    "area_ratio",
    "aspect_log",
    "inner_gray_mean",
    "inner_gray_std",
    "ring_gray_mean",
    "ring_gray_std",
    "mean_shift",
    "std_ratio",
    "inner_sat_mean",
    "ring_sat_mean",
    "sat_diff",
    "canny_inner_density",
    "canny_ring_density",
    "canny_ratio",
    "sobel_mean",
    "sobel_p90",
    "laplacian_ratio",
    "blackhat_p90",
    "tophat_p90",
    "ring_extreme_frac",
)


def extract_patch_features(image_bgr: np.ndarray, bbox: Dict[str, int]) -> np.ndarray:
    """
    Extracts 24 resolution-invariant visual, textural, edge, and ring-contrast features
    for a candidate bounding box to distinguish real vehicle damage from clean car parts,
    glossy paint reflections, chrome grilles, wheels, and studio backgrounds.
    """
    h, w = image_bgr.shape[:2]
    x = max(0, int(bbox.get("x", 0)))
    y = max(0, int(bbox.get("y", 0)))
    bw = max(2, min(w - x, int(bbox.get("w", 2))))
    bh = max(2, min(h - y, int(bbox.get("h", 2))))

    pad_x = max(6, int(bw * 0.45))
    pad_y = max(6, int(bh * 0.45))
    rx1 = max(0, x - pad_x)
    ry1 = max(0, y - pad_y)
    rx2 = min(w, x + bw + pad_x)
    ry2 = min(h, y + bh + pad_y)

    roi_bgr = image_bgr[y:y + bh, x:x + bw]
    outer_bgr = image_bgr[ry1:ry2, rx1:rx2]

    roi_gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
    outer_gray = cv2.cvtColor(outer_bgr, cv2.COLOR_BGR2GRAY)
    roi_hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
    outer_hsv = cv2.cvtColor(outer_bgr, cv2.COLOR_BGR2HSV)

    # Build ring mask excluding the inner bounding box inside outer_bgr
    ring_mask = np.ones(outer_gray.shape, dtype=bool)
    ix1, iy1 = x - rx1, y - ry1
    ring_mask[iy1:iy1 + bh, ix1:ix1 + bw] = False
    ring_pixels_gray = outer_gray[ring_mask]
    ring_pixels_sat = outer_hsv[:, :, 1][ring_mask]

    if ring_pixels_gray.size == 0:
        ring_pixels_gray = outer_gray.ravel()
        ring_pixels_sat = outer_hsv[:, :, 1].ravel()

    inner_gray_mean = float(np.mean(roi_gray))
    inner_gray_std = float(np.std(roi_gray))
    ring_gray_mean = float(np.mean(ring_pixels_gray))
    ring_gray_std = float(np.std(ring_pixels_gray))

    inner_sat_mean = float(np.mean(roi_hsv[:, :, 1]))
    ring_sat_mean = float(np.mean(ring_pixels_sat))

    # Edge & gradient concentration inside ROI vs surrounding ring
    edges_outer = cv2.Canny(outer_gray, 75, 175)
    edges_inner = edges_outer[iy1:iy1 + bh, ix1:ix1 + bw]
    edges_ring = edges_outer[ring_mask] if ring_pixels_gray.size > 0 else edges_outer.ravel()

    canny_inner_density = float(np.count_nonzero(edges_inner)) / float(max(1, edges_inner.size))
    canny_ring_density = float(np.count_nonzero(edges_ring)) / float(max(1, edges_ring.size))
    canny_ratio = (canny_inner_density + 0.01) / (canny_ring_density + 0.01)

    gx = cv2.Sobel(roi_gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(roi_gray, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = cv2.magnitude(gx, gy)
    sobel_mean = float(np.mean(grad_mag))
    sobel_p90 = float(np.percentile(grad_mag, 90))

    lap_inner = float(cv2.Laplacian(roi_gray, cv2.CV_32F).var())
    lap_outer = float(cv2.Laplacian(outer_gray, cv2.CV_32F).var())
    laplacian_ratio = (lap_inner + 1.0) / (lap_outer + 1.0)

    k_sz = max(7, min(25, int(min(bw, bh) * 0.25) | 1))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k_sz, k_sz))
    bh_roi = cv2.morphologyEx(roi_gray, cv2.MORPH_BLACKHAT, kernel)
    th_roi = cv2.morphologyEx(roi_gray, cv2.MORPH_TOPHAT, kernel)
    blackhat_p90 = float(np.percentile(bh_roi, 90))
    tophat_p90 = float(np.percentile(th_roi, 90))

    ring_extreme_frac = float(np.mean((ring_pixels_gray > 238) | (ring_pixels_gray < 18)))

    safe_w = float(max(1, w))
    safe_h = float(max(1, h))
    x_center = (x + bw / 2.0) / safe_w
    y_center = (y + bh / 2.0) / safe_h
    w_norm = bw / safe_w
    h_norm = bh / safe_h
    area_ratio = (bw * bh) / (safe_w * safe_h)
    aspect_log = float(np.log((bw + 1.0) / (bh + 1.0)))

    return np.array(
        [
            x_center,
            y_center,
            w_norm,
            h_norm,
            area_ratio,
            aspect_log,
            inner_gray_mean,
            inner_gray_std,
            ring_gray_mean,
            ring_gray_std,
            abs(inner_gray_mean - ring_gray_mean),
            inner_gray_std / (ring_gray_std + 5.0),
            inner_sat_mean,
            ring_sat_mean,
            abs(inner_sat_mean - ring_sat_mean),
            canny_inner_density,
            canny_ring_density,
            canny_ratio,
            sobel_mean,
            sobel_p90,
            laplacian_ratio,
            blackhat_p90,
            tophat_p90,
            ring_extreme_frac,
        ],
        dtype=np.float32,
    )
