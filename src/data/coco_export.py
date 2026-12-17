"""Offline YOLO-to-COCO dataset annotation exporter.

Converts normalized YOLO ``.txt`` detection labels (``class_id x_center y_center
width height``) into standard COCO JSON format using actual image dimensions
read with Pillow.

Category ID mapping:
    0-indexed YOLO ``class_id`` values map deterministically to 1-indexed COCO
    ``category_id`` values (``category_id = class_id + 1``) so ID ``0`` is
    reserved and never collides with background conventions in COCO tools.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Sequence

from PIL import Image

SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
)


def _parse_yolo_line(
    line: str,
    num_classes: int,
) -> tuple[int, float, float, float, float] | None:
    """Parse a single YOLO label line into (class_id, xc, yc, w, h) or None."""
    stripped = line.strip()
    if not stripped:
        return None
    parts = stripped.split()
    if len(parts) < 5:
        return None
    try:
        class_id_raw = int(parts[0])
        xc = float(parts[1])
        yc = float(parts[2])
        w = float(parts[3])
        h = float(parts[4])
    except ValueError:
        return None

    if class_id_raw < 0 or class_id_raw >= num_classes:
        return None
    if not all(math.isfinite(v) for v in (xc, yc, w, h)):
        return None
    if w <= 0.0 or h <= 0.0:
        return None
    return class_id_raw, xc, yc, w, h


def _yolo_to_coco_bbox(
    xc: float,
    yc: float,
    w: float,
    h: float,
    img_width: int,
    img_height: int,
) -> tuple[list[float], float] | None:
    """Convert normalized YOLO coordinates to clamped COCO [x, y, w, h] and area."""
    x_min = max(0.0, (xc - w / 2.0) * img_width)
    y_min = max(0.0, (yc - h / 2.0) * img_height)
    x_max = min(float(img_width), (xc + w / 2.0) * img_width)
    y_max = min(float(img_height), (yc + h / 2.0) * img_height)

    box_w = x_max - x_min
    box_h = y_max - y_min
    if box_w <= 0.0 or box_h <= 0.0:
        return None
    return [x_min, y_min, box_w, box_h], box_w * box_h


def export_yolo_to_coco(
    images_dir: str | Path,
    labels_dir: str | Path,
    class_names: Sequence[str],
    output_json: str | Path | None = None,
) -> dict[str, Any]:
    """Convert a directory of YOLO labels and images into a COCO dictionary.

    Args:
        images_dir: Directory containing dataset images.
        labels_dir: Directory containing matching ``<stem>.txt`` YOLO label files.
        class_names: Ordered class names where index ``i`` corresponds to YOLO
            ``class_id == i`` and COCO ``category_id == i + 1``.
        output_json: Optional path where the resulting COCO JSON will be written.

    Returns:
        Dictionary with standard COCO top-level keys: ``images``,
        ``annotations``, and ``categories``.
    """
    images_path = Path(images_dir)
    labels_path = Path(labels_dir)
    if not images_path.is_dir():
        raise FileNotFoundError(f"Images directory not found: {images_path}")

    image_files = sorted(
        (
            p
            for p in images_path.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
        ),
        key=lambda p: p.name,
    )

    categories: list[dict[str, Any]] = [
        {"id": idx + 1, "name": name, "supercategory": "object"}
        for idx, name in enumerate(class_names)
    ]
    images: list[dict[str, Any]] = []
    annotations: list[dict[str, Any]] = []

    annotation_id = 1
    num_classes = len(class_names)

    for image_id, img_file in enumerate(image_files, start=1):
        with Image.open(img_file) as img:
            img_width, img_height = img.size

        images.append(
            {
                "id": image_id,
                "file_name": img_file.name,
                "width": img_width,
                "height": img_height,
            }
        )

        label_file = labels_path / f"{img_file.stem}.txt"
        if not label_file.is_file():
            continue

        for raw_line in label_file.read_text(encoding="utf-8").splitlines():
            parsed = _parse_yolo_line(raw_line, num_classes)
            if parsed is None:
                continue
            class_id, xc, yc, w, h = parsed
            converted = _yolo_to_coco_bbox(xc, yc, w, h, img_width, img_height)
            if converted is None:
                continue
            bbox, area = converted
            annotations.append(
                {
                    "id": annotation_id,
                    "image_id": image_id,
                    "category_id": class_id + 1,
                    "bbox": bbox,
                    "area": area,
                    "iscrowd": 0,
                }
            )
            annotation_id += 1

    coco: dict[str, Any] = {
        "images": images,
        "annotations": annotations,
        "categories": categories,
    }

    if output_json is not None:
        out_path = Path(output_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(coco, indent=2), encoding="utf-8")

    return coco
