"""BoundingBox and Prediction representations with geometry and IoU calculations."""
from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple
import math

@dataclass
class BoundingBox:
    xmin: float
    ymin: float
    xmax: float
    ymax: float
    format: str = "xyxy"

    def __post_init__(self):
        if self.xmin > self.xmax:
            self.xmin, self.xmax = self.xmax, self.xmin
        if self.ymin > self.ymax:
            self.ymin, self.ymax = self.ymax, self.ymin

    @property
    def width(self) -> float:
        return max(0.0, self.xmax - self.xmin)

    @property
    def height(self) -> float:
        return max(0.0, self.ymax - self.ymin)

    @property
    def area(self) -> float:
        return self.width * self.height

    def to_xywh(self) -> Tuple[float, float, float, float]:
        cx = (self.xmin + self.xmax) / 2.0
        cy = (self.ymin + self.ymax) / 2.0
        return (cx, cy, self.width, self.height)

    def to_xyxy(self) -> Tuple[float, float, float, float]:
        return (self.xmin, self.ymin, self.xmax, self.ymax)

    def iou(self, other: "BoundingBox") -> float:
        ixmin = max(self.xmin, other.xmin)
        iymin = max(self.ymin, other.ymin)
        ixmax = min(self.xmax, other.xmax)
        iymax = min(self.ymax, other.ymax)

        iw = max(0.0, ixmax - ixmin)
        ih = max(0.0, iymax - iymin)
        intersection = iw * ih

        union = self.area + other.area - intersection
        if union <= 0.0:
            return 0.0
        return intersection / union

    def clip(self, min_val: float = 0.0, max_val: float = 1.0) -> "BoundingBox":
        return BoundingBox(
            xmin=max(min_val, min(max_val, self.xmin)),
            ymin=max(min_val, min(max_val, self.ymin)),
            xmax=max(min_val, min(max_val, self.xmax)),
            ymax=max(min_val, min(max_val, self.ymax)),
        )

@dataclass
class Prediction:
    box: BoundingBox
    class_id: int
    confidence: float
    class_name: Optional[str] = None


def filter_degenerate_boxes(
    predictions: Iterable[Prediction],
    min_area: float = 1.0,
    max_aspect_ratio: float = 12.0,
) -> List[Prediction]:
    """Filter out predictions with tiny or overly elongated bounding boxes.

    Keeps predictions whose bounding box has positive width and height,
    area >= min_area, and aspect ratio max(w / h, h / w) <= max_aspect_ratio.
    """
    if math.isnan(min_area) or min_area < 0.0:
        raise ValueError("min_area must be >= 0")
    if math.isnan(max_aspect_ratio) or max_aspect_ratio < 1.0:
        raise ValueError("max_aspect_ratio must be >= 1.0")

    filtered: List[Prediction] = []
    for pred in predictions:
        width = pred.box.width
        height = pred.box.height
        if (
            not math.isfinite(width)
            or not math.isfinite(height)
            or width <= 0.0
            or height <= 0.0
        ):
            continue
        area = pred.box.area
        if not math.isfinite(area) or area < min_area:
            continue
        aspect_ratio = max(width / height, height / width)
        if not math.isfinite(aspect_ratio) or aspect_ratio > max_aspect_ratio:
            continue
        filtered.append(pred)
    return filtered
