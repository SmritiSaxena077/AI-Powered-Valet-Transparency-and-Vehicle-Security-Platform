# AI Module 1: Automated Vehicle Condition Assessment & Damage Detection

This module implements automated vehicle damage detection and check-in vs checkout inspection comparison using Computer Vision and Deep Learning.

## Architecture & Technology Stack
- **Framework**: Ultralytics YOLOv8 & OpenCV
- **Detection Classes**:
  1. `scratch` - Clearcoat scratches, key marks, and paint abrasions
  2. `dent` - Body panel depressions, door dings, and bumper crumples
  3. `crack` - Windshield, light casing, and bumper fractures
  4. `paint_peel` - Flaking clearcoat and severe paint chips
- **Comparison Engine**:
  - ORB keypoint matching & Homography image perspective alignment
  - Structural Similarity Metric (SSIM) & pixel-differential heatmaps
  - IoU-based damage tracking to differentiate pre-existing vs newly introduced damages

## Operating Modes
1. **YOLO Deep Learning Mode**:
   - Automatically activated when custom trained weights `damage_best.pt` are placed in `ai_models/damage_detection/weights/`.
2. **Computer Vision & Demonstration Heuristic Mode**:
   - Active when custom weights are absent. Uses bilateral filtering, morphological black-hat gradient extraction, contour aspect ratio filtering, and variance analysis to flag real structural discontinuities while clearly stamping the report as `DEMO_CV_HEURISTIC`.

## How to Train Custom YOLOv8 Vehicle Damage Weights

1. **Obtain Vehicle Damage Dataset**:
   Download a labeled vehicle damage dataset in YOLO format (e.g., from Roboflow Universe Car Damage Detection or COCO car-damage subsets).
   Dataset structure:
   ```
   dataset/
   ├── data.yaml
   ├── train/
   │   ├── images/
   │   └── labels/
   └── valid/
       ├── images/
       └── labels/
   ```

2. **Execute Training Script**:
   ```python
   from ultralytics import YOLO

   # Initialize YOLOv8 nano model
   model = YOLO("yolov8n.pt")

   # Train on vehicle damage dataset
   model.train(
       data="dataset/data.yaml",
       epochs=50,
       imgsz=640,
       batch=16,
       device=0, # GPU device or 'cpu'
       name="valet_damage_model"
   )

   # Export best weights
   # Copy runs/detect/valet_damage_model/weights/best.pt -> ai_models/damage_detection/weights/damage_best.pt
   ```

3. **Incorporate Weights**:
   Place the resulting `best.pt` file at `ai_models/damage_detection/weights/damage_best.pt`. The platform will automatically load it on next startup.
