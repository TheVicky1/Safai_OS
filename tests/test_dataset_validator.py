import pytest
from src.data.validator import validate_yolo_annotation_line

def test_validate_yolo_valid_line():
    ok, err = validate_yolo_annotation_line("0 0.5 0.5 0.2 0.3", num_classes=5)
    assert ok
    assert err == ""

def test_validate_yolo_out_of_bounds_class():
    ok, err = validate_yolo_annotation_line("7 0.5 0.5 0.2 0.3", num_classes=5)
    assert not ok
    assert "Class ID 7 out of range" in err

def test_validate_yolo_out_of_bounds_coord():
    ok, err = validate_yolo_annotation_line("0 1.2 0.5 0.2 0.3", num_classes=5)
    assert not ok
    assert "out of bounds" in err


def test_validate_split_ratios_valid():
    from src.data.validator import validate_split_ratios

    summary = validate_split_ratios({"train": 800, "val": 100, "test": 100})
    assert summary["total"] == 1000
    assert summary["percentages"] == {"train": 80.0, "val": 10.0, "test": 10.0}


def test_validate_split_ratios_missing_empty_and_below_threshold():
    from src.data.validator import validate_split_ratios

    with pytest.raises(ValueError, match="Missing required split"):
        validate_split_ratios({"train": 90, "val": 10})
    with pytest.raises(ValueError, match="must not be empty"):
        validate_split_ratios({"train": 90, "val": 0, "test": 10})
    with pytest.raises(ValueError, match="val.*below minimum"):
        validate_split_ratios({"train": 90, "val": 2, "test": 8}, min_val_ratio=0.05)
    with pytest.raises(ValueError, match="test.*below minimum"):
        validate_split_ratios({"train": 90, "val": 8, "test": 2}, min_test_ratio=0.05)
