"""Offline unit tests for src/data/coco_export.py."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from src.data.coco_export import export_yolo_to_coco


def _make_image(path: Path, width: int, height: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width, height), color=(120, 140, 160)).save(path)


def test_export_yolo_to_coco_converts_boxes_and_writes_json(tmp_path: Path) -> None:
    images_dir = tmp_path / "images"
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir(parents=True)

    _make_image(images_dir / "img_01.png", 200, 100)
    _make_image(images_dir / "img_02.jpg", 400, 300)

    # Box 1: class 0, center=(0.5, 0.5), size=(0.2, 0.4) -> [80, 30, 40, 40], area=1600
    # Box 2: class 1, center=(0.25, 0.75), size=(0.5, 0.5) -> [0, 50, 100, 50], area=5000
    (labels_dir / "img_01.txt").write_text(
        "0 0.5 0.5 0.2 0.4\n1 0.25 0.75 0.5 0.5\n",
        encoding="utf-8",
    )
    # img_02 has a single class 0 box: [40, 60, 80, 90], area=7200
    (labels_dir / "img_02.txt").write_text(
        "0 0.2 0.35 0.2 0.3\n",
        encoding="utf-8",
    )

    out_json = tmp_path / "out" / "annotations.json"
    coco = export_yolo_to_coco(
        images_dir=images_dir,
        labels_dir=labels_dir,
        class_names=["waste", "overflow_bin"],
        output_json=out_json,
    )

    assert out_json.is_file()
    loaded = json.loads(out_json.read_text(encoding="utf-8"))
    assert loaded == coco

    assert coco["categories"] == [
        {"id": 1, "name": "waste", "supercategory": "object"},
        {"id": 2, "name": "overflow_bin", "supercategory": "object"},
    ]
    assert coco["images"] == [
        {"id": 1, "file_name": "img_01.png", "width": 200, "height": 100},
        {"id": 2, "file_name": "img_02.jpg", "width": 400, "height": 300},
    ]
    assert len(coco["annotations"]) == 3

    ann1, ann2, ann3 = coco["annotations"]
    assert ann1["id"] == 1
    assert ann1["image_id"] == 1
    assert ann1["category_id"] == 1
    assert ann1["bbox"] == pytest.approx([80.0, 30.0, 40.0, 40.0])
    assert ann1["area"] == pytest.approx(1600.0)
    assert ann1["iscrowd"] == 0

    assert ann2["id"] == 2
    assert ann2["image_id"] == 1
    assert ann2["category_id"] == 2
    assert ann2["bbox"] == pytest.approx([0.0, 50.0, 100.0, 50.0])
    assert ann2["area"] == pytest.approx(5000.0)

    assert ann3["id"] == 3
    assert ann3["image_id"] == 2
    assert ann3["category_id"] == 1
    assert ann3["bbox"] == pytest.approx([40.0, 60.0, 80.0, 90.0])
    assert ann3["area"] == pytest.approx(7200.0)


def test_export_yolo_to_coco_handles_zero_labels_and_malformed_lines(
    tmp_path: Path,
) -> None:
    images_dir = tmp_path / "images"
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir(parents=True)

    _make_image(images_dir / "a_no_label.png", 100, 100)
    _make_image(images_dir / "b_empty_label.png", 100, 100)
    _make_image(images_dir / "c_malformed.png", 100, 100)
    (images_dir / "notes.txt").write_text("ignored non-image", encoding="utf-8")

    (labels_dir / "b_empty_label.txt").write_text("\n   \n", encoding="utf-8")
    (labels_dir / "c_malformed.txt").write_text(
        "\n".join(
            [
                "not enough tokens 0.5",
                "bad 0.5 0.5 0.2 0.2",
                "0 nan 0.5 0.2 0.2",
                "0 0.5 inf 0.2 0.2",
                "5 0.5 0.5 0.2 0.2",
                "-1 0.5 0.5 0.2 0.2",
                "0 0.5 0.5 0.0 0.2",
                "0 0.5 0.5 -0.1 0.2",
                "0 0.5 0.5 0.5 0.5",
            ]
        ),
        encoding="utf-8",
    )

    coco = export_yolo_to_coco(
        images_dir=images_dir,
        labels_dir=labels_dir,
        class_names=["waste"],
    )

    assert [img["file_name"] for img in coco["images"]] == [
        "a_no_label.png",
        "b_empty_label.png",
        "c_malformed.png",
    ]
    assert len(coco["annotations"]) == 1
    assert coco["annotations"][0]["image_id"] == 3
    assert coco["annotations"][0]["bbox"] == pytest.approx([25.0, 25.0, 50.0, 50.0])


def test_export_yolo_to_coco_raises_for_missing_images_dir(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        export_yolo_to_coco(
            images_dir=tmp_path / "missing",
            labels_dir=tmp_path / "labels",
            class_names=["waste"],
        )
