# SafaiOS - Evaluation Methodology and Benchmark Protocol

This document defines the quantitative evaluation methodology, stratification dimensions, operational operating points, and benchmark datasets used to assess the SafaiOS YOLO11s detection engine.

## Glossary of Object Detection Metrics

| Metric | Full name | How to read it |
| --- | --- | --- |
| IoU | Intersection over Union | Area shared by a predicted box and an annotated box divided by the area covered by either box. A score of 0 means no overlap, and 1 means the boxes coincide. |
| Precision | Positive Predictive Value | Fraction of reported detections that match an annotated object of the correct class at the chosen IoU threshold. Extra boxes can count as false positives. |
| Recall | Sensitivity (True Positive Rate) | Fraction of annotated objects matched by a detection of the correct class. Missed objects lower recall. |
| F1 | F1 Score | Harmonic mean of precision and recall at a chosen operating point. A low value for either metric pulls F1 down. |
| mAP@50 | Mean Average Precision at IoU 0.50 | For each class, summarize its precision-recall curve across detection confidence scores using IoU 0.50 for matching. Then average those class scores. |
| mAP@50-95 | Mean Average Precision across IoU 0.50 to 0.95 | Average the class scores across ten matching thresholds in 0.05 steps. Higher thresholds demand closer box alignment. |

At one confidence threshold, suppose the detector reports five boxes and correctly matches four of six annotated objects. Precision is 4/5 (80%), recall is 4/6 (about 67%), and F1 is about 73%. The mAP scores summarize the precision-recall curve across confidence thresholds.

The IoU used to match a prediction to an annotation during evaluation is separate from the IoU setting used to suppress overlapping predictions.

For further reading, see the [Ultralytics metric definitions](https://docs.ultralytics.com/guides/yolo-performance-metrics).

---

## 1. Operating Metrics vs Summary Metrics

Computer vision research benchmarks often report peak metrics across an optimal confidence sweep curve. In real-world municipal deployments, however, edge camera hardware operates at a **fixed operating threshold**.

SafaiOS evaluates and reports both:

### 1.1 Summary Metrics (Optimal Sweep)
- **`box.mp` (Mean Precision)**: Mean precision across all classes at peak F1 threshold.
- **`box.mr` (Mean Recall)**: Mean recall across all classes at peak F1 threshold.
- **`box.map50` (mAP at IoU=0.50)**: Mean Average Precision at 0.50 intersection-over-union.
- **`box.map50-95` (COCO mAP)**: Mean Average Precision averaged across 10 IoU thresholds from 0.50 to 0.95 in steps of 0.05.

### 1.2 Operational Operating Point (Field Deployment)
Evaluated strictly at the fixed operational thresholds configured on edge devices:
- **Operational Confidence**: `conf = 0.25`.
- **Operational IoU Threshold**: `iou = 0.60`.
- **Class-Specific NMS**: Applied independently across all 5 classes to prevent cross-class suppression in dense waste piles.

---

## 2. Stratification Dimensions

To ensure model fairness, high recall on small litter items, and robustness in cluttered environments, test evaluations are stratified across three key dimensions:

### 2.1 Relative Scale Stratum
Waste items vary drastically in size, from small candy wrappers to large cardboard shipping boxes:
- **Small Objects**: Normalized bounding box area $< 0.025$ of the total frame.
- **Medium Objects**: Normalized bounding box area between $0.025$ and $0.050$.
- **Large Objects**: Normalized bounding box area $> 0.050$.

Evaluation reports track Precision, Recall, and F1 separately for each scale tier to prevent large object scores from masking small litter false negatives.

### 2.2 Pairwise Overlap Stratum
Real-world municipal waste frequently accumulates in overlapping piles:
- **Isolated Objects**: Ground truth boxes with pairwise IoU $< 0.10$ with all other boxes in the image.
- **Overlapping / Cluttered Objects**: Ground truth boxes with pairwise IoU $\ge 0.10$ with at least one other box in the image.

The greedy matching algorithm evaluates how effectively class-specific NMS separates overlapping instances.

### 2.3 Environmental Domain Stratum
- **Urban Paved Surfaces**: Concrete roads, footpaths, asphalt streets.
- **Unpaved / Natural Ground**: Soil, sand, grass, open fields.
- **Drainage & Water Channels**: Canals, gutters, stormwater drains.
- **Adverse Lighting**: Direct midday glare, deep cast shadows, low-light dusk conditions.

---

## 3. Benchmark Datasets and Split Isolation

SafaiOS enforces strict data hygiene to eliminate data leakage and ensure reproducible benchmarks:

```text
┌─────────────────────────────────────────────────────────────┐
│                 SafaiOS Benchmark Datasets                  │
│                                                             │
│  [ SafaiOS Dataset v10k ]                                   │
│  - 10,000 Curated, Verified Municipal Waste Images          │
│  - Training Split: 7,000 images (70%)                       │
│  - Validation Split: 1,500 images (15%)                     │
│  - Test Split: 1,500 images (15%)                           │
│                                                             │
│  [ India Real-World Benchmark ]                             │
│  - 2,500 Field-captured urban images                        │
│  - 100% Isolated from training splits                       │
│  - High visual complexity, varied camera angles             │
└─────────────────────────────────────────────────────────────┘
```

### 3.1 Zero Data Leakage Rule
1. **Sha256 Hash Deduplication**: Exact duplicates across splits are strictly prohibited and enforced by automated tests (`test_06_exact_duplicate_rejected`).
2. **Perceptual Near-Duplicate Filtering**: Phash algorithms flag near-duplicate video frames captured in rapid succession.
3. **Locked Test Set Immutability**: The test set is cryptographically sealed; training scripts are barred from accessing or modifying test split directories.

---

## 4. Mathematical Formulations

### 4.1 Intersection over Union (IoU)
For predicted bounding box $B_p$ and ground truth box $B_g$:
$$\text{IoU}(B_p, B_g) = \frac{\text{Area}(B_p \cap B_g)}{\text{Area}(B_p \cup B_g)}$$

### 4.2 Precision and Recall at Operational Threshold
For detections with confidence $\ge 0.25$ and matched at $\text{IoU} \ge 0.50$:
$$\text{Precision} = \frac{\text{True Positives}}{\text{True Positives} + \text{False Positives}}$$
$$\text{Recall} = \frac{\text{True Positives}}{\text{True Positives} + \text{False Negatives}}$$
$$\text{F1 Score} = 2 \times \frac{\text{Precision} \times \text{Recall}}{\text{Precision} + \text{Recall}}$$
