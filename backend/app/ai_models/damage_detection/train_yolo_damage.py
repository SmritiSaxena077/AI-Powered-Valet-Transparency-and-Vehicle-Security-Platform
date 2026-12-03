"""
YOLOv8 Vehicle Damage Training & Export Pipeline (Phase 2)
Fine-tunes a pretrained YOLOv8 detector/segmenter on the 9 standardized valet damage classes
defined in dataset_damage.yaml (compatible with CarDD, VehiDE, and Roboflow vehicle damage datasets).

Install ML training dependencies before running:
  pip install ultralytics torch torchvision

Example usage:
  python -m app.ai_models.damage_detection.train_yolo_damage --epochs 50 --imgsz 640
"""

import argparse
import shutil
from pathlib import Path


def train_damage_model(
    base_model: str = "yolov8s.pt",
    data_yaml: str = "app/ai_models/damage_detection/dataset_damage.yaml",
    epochs: int = 50,
    imgsz: int = 640,
    batch: int = 16,
    output_weights: str = "ai_models/damage_detection/weights/damage_best.pt",
) -> Path:
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError(
            "ultralytics is required for YOLO model training. Install via: pip install ultralytics"
        ) from exc

    yaml_path = Path(data_yaml).resolve()
    if not yaml_path.exists():
        raise FileNotFoundError(f"Dataset YAML not found: {yaml_path}")

    model = YOLO(base_model)
    results = model.train(
        data=str(yaml_path),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        project="runs/valet_damage",
        name="yolov8_9class",
        exist_ok=True,
        patience=15,
        hsv_h=0.015,
        hsv_s=0.4,
        hsv_v=0.4,  # Lighting robustness
        degrees=8.0,
        fliplr=0.5,
    )

    best_ckpt = Path(results.save_dir) / "weights" / "best.pt"
    if not best_ckpt.exists():
        raise FileNotFoundError(f"Expected trained checkpoint missing at {best_ckpt}")

    dest = Path(output_weights)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_ckpt, dest)
    print(f"[TRAIN COMPLETE] Exported production weights -> {dest}")
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train YOLOv8 9-class Vehicle Damage Detector")
    parser.add_argument("--model", default="yolov8s.pt", help="Pretrained YOLO backbone (e.g. yolov8s.pt or yolov8s-seg.pt)")
    parser.add_argument("--data", default="app/ai_models/damage_detection/dataset_damage.yaml")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    args = parser.parse_args()

    train_damage_model(
        base_model=args.model,
        data_yaml=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
    )
