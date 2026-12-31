import pytest
from src.detection.boxes import BoundingBox
from src.data.augmentation import (
    horizontal_flip_bbox,
    rotate_90_bbox,
    scale_bbox,
    vertical_flip_bbox,
)

def test_horizontal_flip():
    box = BoundingBox(xmin=0.1, ymin=0.2, xmax=0.4, ymax=0.6)
    flipped = horizontal_flip_bbox(box)
    assert pytest.approx(flipped.xmin) == 0.6
    assert pytest.approx(flipped.xmax) == 0.9
    assert pytest.approx(flipped.ymin) == 0.2
    assert pytest.approx(flipped.ymax) == 0.6

def test_vertical_flip_and_round_trip():
    box = BoundingBox(xmin=0.1, ymin=0.2, xmax=0.4, ymax=0.6)
    flipped = vertical_flip_bbox(box)
    assert flipped.xmin <= flipped.xmax
    assert flipped.ymin <= flipped.ymax
    assert pytest.approx(flipped.xmin) == 0.1
    assert pytest.approx(flipped.xmax) == 0.4
    assert pytest.approx(flipped.ymin) == 0.4
    assert pytest.approx(flipped.ymax) == 0.8

    restored = vertical_flip_bbox(flipped)
    assert pytest.approx(restored.to_xyxy()) == box.to_xyxy()

def test_rotate_90_clockwise_and_counter_clockwise():
    box = BoundingBox(xmin=0.1, ymin=0.2, xmax=0.3, ymax=0.6)

    cw = rotate_90_bbox(box, clockwise=True)
    assert cw.xmin <= cw.xmax
    assert cw.ymin <= cw.ymax
    assert pytest.approx(cw.to_xyxy()) == (0.4, 0.1, 0.8, 0.3)

    ccw = rotate_90_bbox(box, clockwise=False)
    assert ccw.xmin <= ccw.xmax
    assert ccw.ymin <= ccw.ymax
    assert pytest.approx(ccw.to_xyxy()) == (0.2, 0.7, 0.6, 0.9)

    assert pytest.approx(rotate_90_bbox(cw, clockwise=False).to_xyxy()) == box.to_xyxy()

@pytest.mark.parametrize("clockwise", [True, False])
def test_rotate_90_four_step_round_trip(clockwise):
    box = BoundingBox(xmin=0.15, ymin=0.25, xmax=0.45, ymax=0.75)
    current = box
    for _ in range(4):
        current = rotate_90_bbox(current, clockwise=clockwise)
        assert current.xmin <= current.xmax
        assert current.ymin <= current.ymax
    assert pytest.approx(current.to_xyxy()) == box.to_xyxy()

def test_scale_bbox():
    box = BoundingBox(xmin=0.2, ymin=0.2, xmax=0.4, ymax=0.4)
    scaled = scale_bbox(box, scale_x=2.0, scale_y=2.0)
    # Original center: (0.3, 0.3), width: 0.2, height: 0.2
    # Scaled width: 0.4, height: 0.4 -> xmin: 0.1, xmax: 0.5
    assert pytest.approx(scaled.xmin) == 0.1
    assert pytest.approx(scaled.xmax) == 0.5
