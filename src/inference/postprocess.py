"""Postprocessing utilities for filtering, summarizing, and suppressing predictions."""
import math
from typing import List
from src.detection.boxes import Prediction

def filter_by_confidence(
    predictions: List[Prediction],
    min_conf: float,
    class_thresholds: dict[str, float] | None = None,
) -> List[Prediction]:
    """Keep predictions at or above their class-name override or min_conf.

    Raise ValueError if any override is outside [0.0, 1.0].
    """
    if not class_thresholds:
        return [p for p in predictions if p.confidence >= min_conf]

    for class_name, threshold in class_thresholds.items():
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"Threshold for {class_name!r} must be within [0.0, 1.0]")

    kept = []
    for prediction in predictions:
        threshold = min_conf
        if prediction.class_name is not None:
            threshold = class_thresholds.get(prediction.class_name, min_conf)
        if prediction.confidence >= threshold:
            kept.append(prediction)
    return kept


def summarize_detections(
    detections: List[Prediction],
) -> dict[str, dict[int, int] | float | None]:
    """Return class_counts keyed by class ID and the overall highest_confidence.

    Empty input returns an empty class_counts dict and a highest_confidence of None.
    """
    class_counts: dict[int, int] = {}
    highest_confidence: float | None = None
    for detection in detections:
        class_counts[detection.class_id] = class_counts.get(detection.class_id, 0) + 1
        if highest_confidence is None or detection.confidence > highest_confidence:
            highest_confidence = detection.confidence
    return {"class_counts": class_counts, "highest_confidence": highest_confidence}

def filter_by_class(predictions: List[Prediction], allowed_classes: List[int]) -> List[Prediction]:
    """Filters predictions to only those in the allowed_classes set."""
    allowed = set(allowed_classes)
    return [p for p in predictions if p.class_id in allowed]

def apply_class_specific_nms(predictions: List[Prediction], iou_threshold: float = 0.5) -> List[Prediction]:
    """Applies greedy Non-Maximum Suppression per class."""
    by_class = {}
    for p in predictions:
        by_class.setdefault(p.class_id, []).append(p)

    kept = []
    for cls_id, preds in by_class.items():
        sorted_preds = sorted(preds, key=lambda x: x.confidence, reverse=True)
        suppressed = [False] * len(sorted_preds)

        for i in range(len(sorted_preds)):
            if suppressed[i]:
                continue
            kept.append(sorted_preds[i])
            for j in range(i + 1, len(sorted_preds)):
                if not suppressed[j]:
                    if sorted_preds[i].box.iou(sorted_preds[j].box) >= iou_threshold:
                        suppressed[j] = True
    return kept


def limit_detections(
    predictions: List[Prediction], max_detections: int = 100
) -> List[Prediction]:
    """Return the top ``max_detections`` predictions sorted by descending confidence.

    Validate that ``max_detections`` is a non-boolean integer >= 0, raising
    ``ValueError`` otherwise. ``max_detections == 0`` or empty input returns
    an empty list.
    """
    if (
        isinstance(max_detections, bool)
        or not isinstance(max_detections, int)
        or max_detections < 0
    ):
        raise ValueError("max_detections must be a non-boolean integer >= 0")
    if max_detections == 0 or not predictions:
        return []
    for p in predictions:
        if not math.isfinite(p.confidence):
            raise ValueError(
                f"Prediction confidence must be finite, got {p.confidence!r}"
            )
    return sorted(predictions, key=lambda p: p.confidence, reverse=True)[
        :max_detections
    ]
