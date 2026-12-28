import pytest
from src.detection.boxes import BoundingBox, Prediction
from src.detection.matcher import GreedyMatcher, compute_class_prf

def test_greedy_matcher_perfect_match():
    matcher = GreedyMatcher(iou_threshold=0.5)
    gts = [
        (BoundingBox(0.0, 0.0, 1.0, 1.0), 0),
        (BoundingBox(2.0, 2.0, 3.0, 3.0), 1),
    ]
    preds = [
        Prediction(BoundingBox(0.0, 0.0, 1.0, 1.0), class_id=0, confidence=0.9),
        Prediction(BoundingBox(2.0, 2.0, 3.0, 3.0), class_id=1, confidence=0.8),
    ]
    res = matcher.match(gts, preds)
    assert res["tp_count"] == 2
    assert res["fn_count"] == 0
    assert res["fp_total"] == 0

def test_greedy_matcher_confusion_and_miss():
    matcher = GreedyMatcher(iou_threshold=0.5)
    gts = [
        (BoundingBox(0.0, 0.0, 1.0, 1.0), 0),
        (BoundingBox(2.0, 2.0, 3.0, 3.0), 1),
    ]
    # Prediction on box 1 has wrong class_id (2 instead of 0)
    preds = [
        Prediction(BoundingBox(0.0, 0.0, 1.0, 1.0), class_id=2, confidence=0.9),
    ]
    res = matcher.match(gts, preds)
    assert res["tp_count"] == 0
    assert res["fp_confusion"] == 1
    assert res["fn_count"] == 2


def test_compute_class_prf_normal_and_zero_division():
    summary = compute_class_prf(
        tp_counts={0: 8, 1: 0, 2: 0},
        fp_counts={0: 2, 1: 0, 2: 3},
        fn_counts={0: 0, 1: 0, 2: 4},
    )
    assert summary[0]["precision"] == pytest.approx(0.8)
    assert summary[0]["recall"] == pytest.approx(1.0)
    assert summary[0]["f1"] == pytest.approx(2 * 0.8 * 1.0 / 1.8)
    assert summary[1] == {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    assert summary[2] == {"precision": 0.0, "recall": 0.0, "f1": 0.0}


def test_compute_class_prf_rejects_negative_and_non_int():
    with pytest.raises(ValueError, match="non-negative integer"):
        compute_class_prf({0: -1}, {0: 0}, {0: 0})
    with pytest.raises(ValueError, match="non-negative integer"):
        compute_class_prf({0: 1}, {0: True}, {0: 0})  # type: ignore[dict-item]


def test_compute_class_prf_avoids_underflow_on_large_counts():
    summary = compute_class_prf({0: 1}, {0: 10**200}, {0: 10**200})
    assert summary[0]["f1"] > 0.0
