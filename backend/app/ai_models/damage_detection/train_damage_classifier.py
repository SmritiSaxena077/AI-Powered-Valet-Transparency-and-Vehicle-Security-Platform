"""
Train Lightweight Clean-vs-Damaged Vehicle Surface Verifier (Phase 2).
Uses real annotated vehicle damage boxes from Roboflow/YOLO datasets alongside
real undamaged vehicle photographs, clean vehicle parts (wheels, lights, trim),
studio/diagram backdrops, and smooth panel reflections to eliminate false-positive
damage alerts on brand-new cars.

Usage:
  cd backend
  python -m app.ai_models.damage_detection.train_damage_classifier --dataset-dir %TEMP%/valet_ai_train/rf_dataset --clean-dir %TEMP%/valet_ai_train/clean_cars
"""

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, precision_score, recall_score

from app.ai_models.damage_detection.patch_features import FEATURE_NAMES, extract_patch_features


def _yolo_line_to_bbox(line: str, img_w: int, img_h: int) -> Tuple[int, Dict[str, int]]:
    parts = line.strip().split()
    cls_id = int(float(parts[0]))
    xc, yc, bw, bh = float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])
    x1 = max(0, int((xc - bw / 2.0) * img_w))
    y1 = max(0, int((yc - bh / 2.0) * img_h))
    pw = max(4, min(img_w - x1, int(bw * img_w)))
    ph = max(4, min(img_h - y1, int(bh * img_h)))
    return cls_id, {"x": x1, "y": y1, "w": pw, "h": ph}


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


def _propose_raw_cv_boxes(image_bgr: np.ndarray) -> List[Dict[str, int]]:
    """Proposes permissive candidate anomaly boxes so the ML verifier sees all hard negatives."""
    h, w = image_bgr.shape[:2]
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    k_size = max(9, int(min(h, w) * 0.06) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k_size, k_size))
    bh = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
    th = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)
    comb = cv2.addWeighted(bh, 0.65, th, 0.65, 0)
    _, thresh = cv2.threshold(comb, 34, 255, cv2.THRESH_BINARY)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: List[Dict[str, int]] = []
    min_area = max(80.0, float(w * h) * 0.001)
    max_area = float(w * h) * 0.25
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if not (min_area <= area <= max_area):
            continue
        x, y, bw, bh_px = cv2.boundingRect(cnt)
        if bw >= 8 and bh_px >= 8:
            boxes.append({"x": int(x), "y": int(y), "w": int(bw), "h": int(bh_px)})
    return boxes[:12]


def _synthetic_pairs(rng: np.random.Generator) -> Tuple[List[np.ndarray], List[int]]:
    """Adds clean studio car diagrams & glossy panel negatives alongside sharp clear scratches."""
    X_syn: List[np.ndarray] = []
    y_syn: List[int] = []

    # 1) Clean panel + sharp localized scratch (positive = 1)
    for _ in range(90):
        base = rng.integers(50, 175, size=3, dtype=np.int32)
        img = np.full((240, 320, 3), base, dtype=np.uint8)
        x1 = int(rng.integers(45, 95))
        y1 = int(rng.integers(55, 165))
        dx = int(rng.integers(75, 160))
        dy = int(rng.integers(-18, 22))
        col = (240, 244, 248) if np.mean(base) < 130 else (28, 32, 36)
        cv2.line(img, (x1, y1), (x1 + dx, y1 + dy), col, thickness=int(rng.integers(2, 5)))
        bx = max(10, x1 - 4)
        by = max(10, min(y1, y1 + dy) - 6)
        bw = min(300 - bx, dx + 8)
        bh = max(12, abs(dy) + 12)
        X_syn.append(extract_patch_features(img, {"x": bx, "y": by, "w": bw, "h": bh}))
        y_syn.append(1)

    # 2) Clean white/grey studio diagrams & clean reflections (negative = 0)
    for _ in range(90):
        bg = int(rng.integers(228, 254))
        img = np.full((240, 320, 3), bg, dtype=np.uint8)
        # Car side silhouette & two clean black tyres on bright studio background
        cv2.rectangle(img, (48, 85), (272, 168), (225, 228, 232), -1)
        cv2.rectangle(img, (48, 85), (272, 168), (55, 60, 68), 2)
        cv2.circle(img, (92, 170), 24, (24, 26, 28), -1)
        cv2.circle(img, (226, 170), 24, (24, 26, 28), -1)
        for cand in _propose_raw_cv_boxes(img):
            X_syn.append(extract_patch_features(img, cand))
            y_syn.append(0)
        # Random clean car panel gradient (reflection)
        grad_img = np.zeros((240, 320, 3), dtype=np.uint8)
        for r in range(240):
            v = int(60 + 110 * (r / 240.0))
            grad_img[r, :] = (v, min(255, v + 12), min(255, v + 22))
        X_syn.append(extract_patch_features(grad_img, {"x": 80, "y": 70, "w": 120, "h": 50}))
        y_syn.append(0)

    return X_syn, y_syn


def _collect_split(
    split_dir: Path,
    max_images: int,
    rng: np.random.Generator,
) -> Tuple[List[np.ndarray], List[int]]:
    img_dir = split_dir / "images"
    lbl_dir = split_dir / "labels"
    X: List[np.ndarray] = []
    y: List[int] = []
    if not img_dir.exists() or not lbl_dir.exists():
        return X, y

    files = sorted([f for f in img_dir.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png")])
    if len(files) > max_images:
        idxs = rng.choice(len(files), size=max_images, replace=False)
        files = [files[int(i)] for i in sorted(idxs)]

    for img_path in files:
        lbl_path = lbl_dir / f"{img_path.stem}.txt"
        if not lbl_path.exists():
            continue
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        h, w = img.shape[:2]
        gt_boxes: List[Dict[str, int]] = []
        for line in lbl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            _, box = _yolo_line_to_bbox(line, w, h)
            if box["w"] >= 10 and box["h"] >= 10:
                gt_boxes.append(box)
                X.append(extract_patch_features(img, box))
                y.append(1)

        if not gt_boxes:
            continue

        # Sample clean background regions (no overlap with GT boxes) as hard negatives
        neg_added = 0
        for cand in _propose_raw_cv_boxes(img):
            if all(_box_iou(cand, gt) < 0.05 for gt in gt_boxes):
                X.append(extract_patch_features(img, cand))
                y.append(0)
                neg_added += 1
                if neg_added >= max(2, len(gt_boxes)):
                    break

        for _ in range(16):
            if neg_added >= len(gt_boxes):
                break
            bw = int(rng.integers(max(18, int(w * 0.05)), max(28, int(w * 0.25))))
            bh = int(rng.integers(max(18, int(h * 0.05)), max(28, int(h * 0.25))))
            x = int(rng.integers(0, max(1, w - bw)))
            y0 = int(rng.integers(0, max(1, h - bh)))
            cand = {"x": x, "y": y0, "w": bw, "h": bh}
            if all(_box_iou(cand, gt) < 0.02 for gt in gt_boxes):
                X.append(extract_patch_features(img, cand))
                y.append(0)
                neg_added += 1

    return X, y


def _collect_clean_cars(clean_dir: Path, rng: np.random.Generator) -> Tuple[List[np.ndarray], List[int]]:
    X: List[np.ndarray] = []
    y: List[int] = []
    if not clean_dir.exists():
        return X, y

    files = sorted([f for f in clean_dir.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png")])
    for f in files:
        img = cv2.imread(str(f))
        if img is None:
            continue
        h, w = img.shape[:2]
        # Hard negatives from raw CV proposals on real clean vehicles (lights, wheels, grilles, reflections)
        for cand in _propose_raw_cv_boxes(img):
            X.append(extract_patch_features(img, cand))
            y.append(0)
        # Regular clean patches across the clean vehicle body
        for _ in range(18):
            bw = int(rng.integers(max(16, int(w * 0.04)), max(30, int(w * 0.26))))
            bh = int(rng.integers(max(16, int(h * 0.04)), max(30, int(h * 0.26))))
            x = int(rng.integers(0, max(1, w - bw)))
            y0 = int(rng.integers(0, max(1, h - bh)))
            X.append(extract_patch_features(img, {"x": x, "y": y0, "w": bw, "h": bh}))
            y.append(0)
    return X, y


def train_and_export(
    dataset_dir: str,
    clean_dir: str,
    output_path: str = "ai_models/damage_detection/damage_verifier.joblib",
    metrics_path: str = "ai_models/damage_detection/model_metrics.json",
    max_train_images: int = 900,
    max_val_images: int = 250,
) -> Dict[str, object]:
    rng = np.random.default_rng(42)
    ds = Path(dataset_dir)
    cln = Path(clean_dir)

    print(f"[TRAIN] Collecting Roboflow damage dataset from {ds} ...")
    X_tr, y_tr = _collect_split(ds / "train", max_images=max_train_images, rng=rng)
    X_val, y_val = _collect_split(ds / "valid", max_images=max_val_images, rng=rng)

    print(f"[TRAIN] Collecting clean vehicle hard-negative patches from {cln} ...")
    X_cln, y_cln = _collect_clean_cars(cln, rng=rng)
    split_cln = max(1, int(len(X_cln) * 0.75))
    X_tr.extend(X_cln[:split_cln])
    y_tr.extend(y_cln[:split_cln])
    X_val.extend(X_cln[split_cln:])
    y_val.extend(y_cln[split_cln:])

    X_syn, y_syn = _synthetic_pairs(rng)
    half_syn = len(X_syn) // 2
    X_tr.extend(X_syn[:half_syn])
    y_tr.extend(y_syn[:half_syn])
    X_val.extend(X_syn[half_syn:])
    y_val.extend(y_syn[half_syn:])

    X_tr_arr = np.asarray(X_tr, dtype=np.float32)
    y_tr_arr = np.asarray(y_tr, dtype=np.int32)
    X_val_arr = np.asarray(X_val, dtype=np.float32)
    y_val_arr = np.asarray(y_val, dtype=np.int32)

    print(f"[TRAIN] Train samples: {len(X_tr_arr)} (pos={int(np.sum(y_tr_arr==1))}, neg={int(np.sum(y_tr_arr==0))})")
    print(f"[TRAIN] Valid samples: {len(X_val_arr)} (pos={int(np.sum(y_val_arr==1))}, neg={int(np.sum(y_val_arr==0))})")

    hgb = HistGradientBoostingClassifier(
        max_iter=220,
        max_depth=7,
        learning_rate=0.06,
        min_samples_leaf=18,
        l2_regularization=1.0,
        random_state=42,
    )
    hgb.fit(X_tr_arr, y_tr_arr)

    rf = RandomForestClassifier(
        n_estimators=120,
        max_depth=14,
        min_samples_leaf=4,
        n_jobs=-1,
        random_state=42,
    )
    rf.fit(X_tr_arr, y_tr_arr)

    # Evaluate probability threshold >= 0.62 to prioritize near-zero false positives on clean cars
    prob_hgb = hgb.predict_proba(X_val_arr)[:, 1]
    prob_rf = rf.predict_proba(X_val_arr)[:, 1]
    prob_ens = 0.65 * prob_hgb + 0.35 * prob_rf

    decision_threshold = 0.60
    preds = (prob_ens >= decision_threshold).astype(np.int32)
    acc = float(accuracy_score(y_val_arr, preds))
    prec = float(precision_score(y_val_arr, preds, zero_division=0))
    rec = float(recall_score(y_val_arr, preds, zero_division=0))

    # Specific check on held-out clean cars
    clean_neg_mask = np.zeros(len(y_val_arr), dtype=bool)
    clean_val_len = len(X_cln) - split_cln
    start_cln_idx = len(y_val_arr) - len(X_syn[half_syn:]) - clean_val_len
    if clean_val_len > 0:
        clean_neg_mask[start_cln_idx:start_cln_idx + clean_val_len] = True
        clean_fp_rate = float(np.mean(preds[clean_neg_mask] == 1))
    else:
        clean_fp_rate = 0.0

    bundle = {
        "hgb_model": hgb,
        "rf_model": rf,
        "feature_names": list(FEATURE_NAMES),
        "threshold": decision_threshold,
        "ensemble_weights": {"hgb": 0.65, "rf": 0.35},
    }
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, out_p, compress=3)

    metrics = {
        "model_type": "HistGradientBoosting+RandomForest Damage Verifier",
        "train_samples": int(len(X_tr_arr)),
        "validation_samples": int(len(X_val_arr)),
        "decision_threshold": decision_threshold,
        "validation_accuracy": round(acc, 4),
        "validation_precision": round(prec, 4),
        "validation_recall": round(rec, 4),
        "clean_car_false_positive_rate": round(clean_fp_rate, 4),
        "artifact_size_kb": round(out_p.stat().st_size / 1024.0, 1),
    }
    m_p = Path(metrics_path)
    m_p.parent.mkdir(parents=True, exist_ok=True)
    m_p.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    print("[TRAIN COMPLETE]", json.dumps(metrics, indent=2))
    print(classification_report(y_val_arr, preds, target_names=["clean", "damaged"]))
    return metrics


if __name__ == "__main__":
    default_root = Path(tempfile.gettempdir()) / "valet_ai_train"
    parser = argparse.ArgumentParser(description="Train Clean-vs-Damaged Vehicle Surface Classifier")
    parser.add_argument("--dataset-dir", default=str(default_root / "rf_dataset"))
    parser.add_argument("--clean-dir", default=str(default_root / "clean_cars"))
    parser.add_argument("--output", default="ai_models/damage_detection/damage_verifier.joblib")
    parser.add_argument("--metrics", default="ai_models/damage_detection/model_metrics.json")
    args = parser.parse_args()
    train_and_export(args.dataset_dir, args.clean_dir, args.output, args.metrics)
