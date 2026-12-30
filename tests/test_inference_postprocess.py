import pytest
from src.detection.boxes import BoundingBox, Prediction
from src.inference.postprocess import (
    apply_class_specific_nms,
    filter_by_confidence,
    limit_detections,
    summarize_detections,
)

def test_filter_by_confidence():
    b = BoundingBox(0, 0, 1, 1)
    preds = [
        Prediction(b, 0, 0.3),
        Prediction(b, 0, 0.2),
        Prediction(b, 0, 0.9),
    ]
    filtered = filter_by_confidence(preds, min_conf=0.3)
    assert filtered == [preds[0], preds[2]]
    assert filter_by_confidence(preds, 0.3, class_thresholds={}) == filtered


@pytest.mark.parametrize("min_conf", [-0.1, 1.1, float("nan"), float("inf")])
def test_filter_by_confidence_preserves_legacy_global_cutoff(min_conf):
    predictions = [Prediction(BoundingBox(0, 0, 1, 1), 0, 0.5)]
    assert filter_by_confidence(predictions, min_conf) == [
        p for p in predictions if p.confidence >= min_conf
    ]


def test_filter_by_confidence_uses_class_names_and_preserves_order():
    box = BoundingBox(0, 0, 1, 1)
    predictions = [
        Prediction(box, 1, 0.7, "plastic_wrapper_bag"),
        Prediction(box, 1, 0.6, "plastic_wrapper_bag"),
        Prediction(box, 0, 0.2, "plastic_bottle"),
        Prediction(box, 0, 0.1, "plastic_bottle"),
        Prediction(box, 2, 0.4, "metal_can"),
        Prediction(box, 2, 0.3, "metal_can"),
        Prediction(box, 1, 0.4),
        Prediction(box, 0, 0.3),
    ]

    filtered = filter_by_confidence(
        predictions,
        0.4,
        class_thresholds={"plastic_wrapper_bag": 0.7, "plastic_bottle": 0.2},
    )

    assert filtered == [predictions[i] for i in (0, 2, 4, 6)]


def test_filter_by_confidence_accepts_override_endpoints():
    box = BoundingBox(0, 0, 1, 1)
    predictions = [
        Prediction(box, 0, 0.0, "plastic_bottle"),
        Prediction(box, 1, 0.99, "plastic_wrapper_bag"),
        Prediction(box, 1, 1.0, "plastic_wrapper_bag"),
    ]

    assert filter_by_confidence(
        predictions, 0.5, {"plastic_bottle": 0.0, "plastic_wrapper_bag": 1.0}
    ) == [predictions[0], predictions[2]]


@pytest.mark.parametrize("threshold", [-0.01, 1.01, float("nan"), float("inf"), -float("inf")])
def test_filter_by_confidence_rejects_invalid_overrides_even_without_detections(threshold):
    with pytest.raises(ValueError, match="plastic_bottle"):
        filter_by_confidence([], 0.25, class_thresholds={"plastic_bottle": threshold})


def test_summarize_detections_counts_class_ids_and_finds_overall_maximum():
    box = BoundingBox(0, 0, 1, 1)
    detections = [
        Prediction(box, 1, 0.3, "plastic_wrapper_bag"),
        Prediction(box, 0, 0.9, "plastic_bottle"),
        Prediction(box, 1, 0.8),
    ]

    assert summarize_detections(detections) == {
        "class_counts": {1: 2, 0: 1},
        "highest_confidence": 0.9,
    }


def test_summarize_detections_returns_no_maximum_for_empty_input():
    assert summarize_detections([]) == {"class_counts": {}, "highest_confidence": None}

def test_apply_class_specific_nms():
    b1 = BoundingBox(0, 0, 1, 1)
    b2 = BoundingBox(0.1, 0.1, 1.0, 1.0)  # High overlap with b1
    b3 = BoundingBox(5, 5, 6, 6)           # Disjoint

    preds = [
        Prediction(b1, class_id=0, confidence=0.9),
        Prediction(b2, class_id=0, confidence=0.7),  # Should be suppressed
        Prediction(b3, class_id=0, confidence=0.8),  # Kept
        Prediction(b1, class_id=1, confidence=0.6),  # Different class, kept
    ]
    kept = apply_class_specific_nms(preds, iou_threshold=0.5)
    assert len(kept) == 3


def test_limit_detections_truncates_sorted_descending():
    b = BoundingBox(0, 0, 1, 1)
    preds = [
        Prediction(b, 0, 0.2),
        Prediction(b, 0, 0.9),
        Prediction(b, 0, 0.5),
        Prediction(b, 0, 0.7),
    ]
    result = limit_detections(preds, max_detections=2)
    assert result == [preds[1], preds[3]]


def test_limit_detections_zero_returns_empty():
    b = BoundingBox(0, 0, 1, 1)
    preds = [Prediction(b, 0, 0.9)]
    assert limit_detections(preds, max_detections=0) == []


def test_limit_detections_empty_input_returns_empty():
    assert limit_detections([], max_detections=5) == []


def test_limit_detections_larger_than_length_returns_all_sorted():
    b = BoundingBox(0, 0, 1, 1)
    preds = [
        Prediction(b, 0, 0.3),
        Prediction(b, 0, 0.8),
    ]
    result = limit_detections(preds, max_detections=10)
    assert result == [preds[1], preds[0]]


def test_limit_detections_tie_at_cutoff_keeps_input_order():
    b = BoundingBox(0, 0, 1, 1)
    first = Prediction(b, 0, 0.8)
    second = Prediction(b, 0, 0.8)
    result = limit_detections([first, second], max_detections=1)
    assert len(result) == 1 and result[0] is first


@pytest.mark.parametrize("bad", [-1, True, False, 1.5, "5"])
def test_limit_detections_invalid_max_raises_value_error(bad):
    b = BoundingBox(0, 0, 1, 1)
    preds = [Prediction(b, 0, 0.9)]
    with pytest.raises(ValueError):
        limit_detections(preds, max_detections=bad)


def test_limit_detections_rejects_non_finite_confidence():
    b = BoundingBox(0, 0, 1, 1)
    preds = [Prediction(b, 0, float("nan"))]
    with pytest.raises(ValueError, match="finite"):
        limit_detections(preds, max_detections=1)
