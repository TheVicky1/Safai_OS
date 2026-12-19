"""Validation utilities for YOLO annotation formatting and integrity."""
from typing import List, Tuple, Dict, Any
from pathlib import Path

def validate_yolo_annotation_line(line: str, num_classes: int = 5) -> Tuple[bool, str]:
    """Validates a single line of a YOLO format txt annotation file."""
    parts = line.strip().split()
    if not parts:
        return True, ""  # empty line ok

    if len(parts) != 5:
        return False, f"Expected 5 tokens (class cx cy w h), found {len(parts)}"

    try:
        cls_id = int(parts[0])
        cx = float(parts[1])
        cy = float(parts[2])
        w = float(parts[3])
        h = float(parts[4])
    except ValueError:
        return False, "Non-numeric token in annotation"

    if cls_id < 0 or cls_id >= num_classes:
        return False, f"Class ID {cls_id} out of range [0, {num_classes-1}]"

    for name, val in [("cx", cx), ("cy", cy), ("w", w), ("h", h)]:
        if val < 0.0 or val > 1.0:
            return False, f"Normalized coordinate {name}={val} out of bounds [0.0, 1.0]"

    if w <= 0.0 or h <= 0.0:
        return False, f"Width or height is zero or negative (w={w}, h={h})"

    return True, ""


REQUIRED_SPLITS = ("train", "val", "test")


def validate_split_ratios(
    split_counts: Dict[str, int],
    min_val_ratio: float = 0.05,
    min_test_ratio: float = 0.05,
) -> Dict[str, Any]:
    """Validate that train/val/test splits are non-empty and meet minimum ratios.

    Returns a summary dict with total count and per-split percentages.
    Raises ValueError on missing, negative, empty, or under-allocated splits.
    """
    missing = [name for name in REQUIRED_SPLITS if name not in split_counts]
    if missing:
        raise ValueError(f"Missing required split(s): {', '.join(missing)}")

    counts: Dict[str, int] = {}
    for name in REQUIRED_SPLITS:
        count = split_counts[name]
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(
                f"Split '{name}' count must be a non-negative integer, got {count!r}"
            )
        if count == 0:
            raise ValueError(f"Split '{name}' must not be empty")
        counts[name] = count

    total = sum(counts.values())
    ratios = {name: counts[name] / total for name in REQUIRED_SPLITS}
    if ratios["val"] < min_val_ratio:
        raise ValueError(
            f"Split 'val' ratio {ratios['val']:.4f} is below minimum {min_val_ratio:.4f}"
        )
    if ratios["test"] < min_test_ratio:
        raise ValueError(
            f"Split 'test' ratio {ratios['test']:.4f} is below minimum {min_test_ratio:.4f}"
        )

    return {
        "total": total,
        "counts": counts,
        "ratios": ratios,
        "percentages": {name: round(ratios[name] * 100.0, 2) for name in REQUIRED_SPLITS},
    }
