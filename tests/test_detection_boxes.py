import math
import pytest
from src.detection.boxes import BoundingBox, Prediction, filter_degenerate_boxes

def test_bounding_box_properties():
    box = BoundingBox(xmin=10.0, ymin=20.0, xmax=50.0, ymax=80.0)
    assert box.width == 40.0
    assert box.height == 60.0
    assert box.area == 2400.0

def test_bounding_box_inverted_coords():
    box = BoundingBox(xmin=50.0, ymin=80.0, xmax=10.0, ymax=20.0)
    assert box.xmin == 10.0
    assert box.xmax == 50.0
    assert box.ymin == 20.0
    assert box.ymax == 80.0

def test_bounding_box_to_xywh():
    box = BoundingBox(xmin=10.0, ymin=20.0, xmax=50.0, ymax=80.0)
    cx, cy, w, h = box.to_xywh()
    assert cx == 30.0
    assert cy == 50.0
    assert w == 40.0
    assert h == 60.0

def test_bounding_box_iou():
    b1 = BoundingBox(xmin=0.0, ymin=0.0, xmax=10.0, ymax=10.0)
    b2 = BoundingBox(xmin=0.0, ymin=0.0, xmax=10.0, ymax=10.0)
    assert pytest.approx(b1.iou(b2)) == 1.0

    b3 = BoundingBox(xmin=10.0, ymin=10.0, xmax=20.0, ymax=20.0)
    assert b1.iou(b3) == 0.0

    b4 = BoundingBox(xmin=5.0, ymin=0.0, xmax=15.0, ymax=10.0)
    # Area1: 100, Area2: 100, Inter: 5*10=50, Union: 150 -> IoU = 50/150 = 1/3
    assert pytest.approx(b1.iou(b4)) == 1.0 / 3.0

def test_prediction_creation():
    box = BoundingBox(xmin=0.1, ymin=0.2, xmax=0.5, ymax=0.6)
    pred = Prediction(box=box, class_id=0, confidence=0.95, class_name="plastic_bottle")
    assert pred.class_id == 0
    assert pred.confidence == 0.95
    assert pred.class_name == "plastic_bottle"


def _make_pred(xmin: float, ymin: float, xmax: float, ymax: float, class_id: int = 0) -> Prediction:
    return Prediction(
        box=BoundingBox(xmin=xmin, ymin=ymin, xmax=xmax, ymax=ymax),
        class_id=class_id,
        confidence=0.9,
        class_name="waste",
    )


def test_filter_degenerate_boxes_keeps_valid_and_boundary_boxes():
    valid_square = _make_pred(0.0, 0.0, 10.0, 10.0, class_id=1)
    exact_min_area = _make_pred(0.0, 0.0, 1.0, 1.0, class_id=2)
    exact_wide_ratio = _make_pred(0.0, 0.0, 12.0, 1.0, class_id=3)
    exact_tall_ratio = _make_pred(0.0, 0.0, 1.0, 12.0, class_id=4)

    preds = [valid_square, exact_min_area, exact_wide_ratio, exact_tall_ratio]
    result = filter_degenerate_boxes(preds, min_area=1.0, max_aspect_ratio=12.0)

    assert result == preds
    assert result is not preds


def test_filter_degenerate_boxes_rejects_tiny_boxes():
    tiny = _make_pred(0.0, 0.0, 0.5, 0.5, class_id=1)  # area 0.25 < 1.0
    valid = _make_pred(0.0, 0.0, 2.0, 2.0, class_id=2)  # area 4.0 >= 1.0

    result = filter_degenerate_boxes([tiny, valid], min_area=1.0, max_aspect_ratio=12.0)
    assert result == [valid]


def test_filter_degenerate_boxes_rejects_extreme_aspect_ratios():
    wide_sliver = _make_pred(0.0, 0.0, 20.0, 1.0, class_id=1)  # ratio 20:1
    tall_sliver = _make_pred(0.0, 0.0, 1.0, 15.0, class_id=2)  # ratio 15:1
    valid = _make_pred(0.0, 0.0, 10.0, 5.0, class_id=3)  # ratio 2:1

    result = filter_degenerate_boxes(
        [wide_sliver, tall_sliver, valid], min_area=1.0, max_aspect_ratio=12.0
    )
    assert result == [valid]


def test_filter_degenerate_boxes_rejects_zero_dimension_boxes():
    zero_width = _make_pred(5.0, 0.0, 5.0, 10.0, class_id=1)
    zero_height = _make_pred(0.0, 5.0, 10.0, 5.0, class_id=2)
    point_box = _make_pred(3.0, 3.0, 3.0, 3.0, class_id=3)
    valid = _make_pred(0.0, 0.0, 4.0, 4.0, class_id=4)

    # Even with min_area=0.0, zero-width and zero-height boxes must be rejected.
    result = filter_degenerate_boxes(
        [zero_width, zero_height, point_box, valid], min_area=0.0, max_aspect_ratio=12.0
    )
    assert result == [valid]


def test_filter_degenerate_boxes_rejects_non_finite_dimensions():
    inf_box = _make_pred(0.0, 0.0, math.inf, math.inf, class_id=1)
    nan_box = _make_pred(0.0, 0.0, math.nan, 10.0, class_id=2)
    valid = _make_pred(0.0, 0.0, 10.0, 10.0, class_id=3)
    assert filter_degenerate_boxes([inf_box, nan_box, valid]) == [valid]


def test_filter_degenerate_boxes_empty_input():
    assert filter_degenerate_boxes([]) == []


@pytest.mark.parametrize(
    "min_area,max_aspect_ratio",
    [
        (-0.1, 12.0),
        (-100.0, 5.0),
        (math.nan, 12.0),
        (1.0, 0.99),
        (1.0, 0.0),
        (1.0, -2.0),
        (1.0, math.nan),
    ],
)
def test_filter_degenerate_boxes_invalid_parameters(min_area, max_aspect_ratio):
    with pytest.raises(ValueError):
        filter_degenerate_boxes([], min_area=min_area, max_aspect_ratio=max_aspect_ratio)
