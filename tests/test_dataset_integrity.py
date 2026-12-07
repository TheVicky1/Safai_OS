"""Unit tests for class distribution and bbox area sanity checks in scripts/inspect_dataset.py."""

import importlib.util
import sys
from pathlib import Path

import pytest
import yaml
from PIL import Image

_MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "inspect_dataset.py"
_spec = importlib.util.spec_from_file_location("inspect_dataset", _MODULE_PATH)
_module = importlib.util.module_from_spec(_spec)
sys.modules["inspect_dataset"] = _module
_spec.loader.exec_module(_module)

audit_dataset = _module.audit_dataset
parse_args = _module.parse_args
summarize_yolo_labels = _module.summarize_yolo_labels

CLASSES = {
    0: "plastic_bottle",
    1: "plastic_wrapper_bag",
    2: "paper_cardboard",
    3: "glass_bottle_container",
    4: "metal_can",
}


def test_summarize_yolo_labels_counts_classes_empty_files_and_outliers(tmp_path):
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()

    # Normal boxes + tiny outlier (0.02 * 0.02 = 0.0004 < 0.001) + oversized outlier (0.98 * 0.98 = 0.9604 > 0.95)
    (labels_dir / "img_001.txt").write_text(
        "\n".join(
            [
                "0 0.50 0.50 0.20 0.25",  # area = 0.05 (normal)
                "1 0.30 0.40 0.02 0.02",  # area = 0.0004 (tiny)
                "2 0.50 0.50 0.98 0.98",  # area = 0.9604 (oversized)
                "0 0.60 0.60 0.10 0.20",  # area = 0.02 (normal)
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    # Empty label file
    (labels_dir / "img_002.txt").write_text("", encoding="utf-8")
    # Whitespace-only label file
    (labels_dir / "img_003.txt").write_text("   \n\n  ", encoding="utf-8")

    summary = summarize_yolo_labels(labels_dir, classes=CLASSES)

    assert summary["total_labels"] == 3
    assert summary["total_boxes"] == 4
    assert len(summary["empty_label_files"]) == 2
    assert summary["class_counts"][0] == 2
    assert summary["class_counts"][1] == 1
    assert summary["class_counts"][2] == 1
    assert summary["class_counts"][3] == 0
    assert summary["class_counts"][4] == 0

    assert len(summary["tiny_boxes"]) == 1
    assert summary["tiny_boxes"][0]["class_id"] == 1
    assert summary["tiny_boxes"][0]["area"] == pytest.approx(0.0004)

    assert len(summary["oversized_boxes"]) == 1
    assert summary["oversized_boxes"][0]["class_id"] == 2
    assert summary["oversized_boxes"][0]["area"] == pytest.approx(0.9604)

    assert summary["bbox_area_stats"]["min"] == pytest.approx(0.0004)
    assert summary["bbox_area_stats"]["max"] == pytest.approx(0.9604)
    assert summary["bbox_area_stats"]["mean"] == pytest.approx(
        (0.05 + 0.0004 + 0.9604 + 0.02) / 4
    )


def test_audit_dataset_prints_class_counts_and_outlier_warnings(tmp_path, capsys):
    img_dir = tmp_path / "data" / "training" / "images"
    lbl_dir = tmp_path / "data" / "training" / "labels"
    img_dir.mkdir(parents=True)
    lbl_dir.mkdir(parents=True)

    # Create two synthetic tiny PNGs
    Image.new("RGB", (16, 16), color=(120, 140, 160)).save(img_dir / "sample_a.png")
    Image.new("RGB", (16, 16), color=(60, 80, 100)).save(img_dir / "sample_b.png")

    (lbl_dir / "sample_a.txt").write_text(
        "0 0.5 0.5 0.01 0.05\n4 0.5 0.5 0.99 0.97\n",
        encoding="utf-8",
    )
    (lbl_dir / "sample_b.txt").write_text("", encoding="utf-8")

    cfg_path = tmp_path / "dataset.yaml"
    cfg_path.write_text(
        yaml.safe_dump({"path": str(tmp_path / "data"), "names": CLASSES}),
        encoding="utf-8",
    )

    report = audit_dataset(
        data_dir=tmp_path / "data",
        config_path=cfg_path,
        check_boxes=True,
    )
    captured = capsys.readouterr().out

    assert report["total_images"] == 2
    assert report["total_labels"] == 2
    assert report["total_boxes"] == 2
    assert len(report["empty_label_files"]) == 1
    assert len(report["tiny_boxes"]) == 1
    assert len(report["oversized_boxes"]) == 1
    assert report["class_counts"][0] == 1
    assert report["class_counts"][4] == 1

    assert "Per-Class Bounding Box Distribution" in captured
    assert "plastic_bottle" in captured
    assert "metal_can" in captured
    assert "empty label file" in captured
    assert "tiny box" in captured
    assert "oversized box" in captured


def test_parse_args_supports_check_boxes_flag():
    args = parse_args(
        [
            "--data-dir",
            "custom_data",
            "--config",
            "custom.yaml",
            "--check-boxes",
            "--tiny-threshold",
            "0.002",
            "--oversized-threshold",
            "0.90",
        ]
    )
    assert args.data_dir == "custom_data"
    assert args.config == "custom.yaml"
    assert args.check_boxes is True
    assert args.tiny_threshold == pytest.approx(0.002)
    assert args.oversized_threshold == pytest.approx(0.90)


def test_summarize_yolo_labels_rejects_non_finite_coordinates(tmp_path):
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    (labels_dir / "bad.txt").write_text(
        "\n".join(
            [
                "0 0.5 0.5 nan 0.25",
                "1 0.5 0.5 inf 0.25",
                "2 0.5 0.5 0.20 0.25",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    summary = summarize_yolo_labels(labels_dir, classes=CLASSES)

    assert summary["total_boxes"] == 1
    assert len(summary["invalid_label_files"]) == 2
    assert summary["bbox_area_stats"]["mean"] == pytest.approx(0.05)


def test_summarize_yolo_labels_rejects_reversed_thresholds(tmp_path):
    with pytest.raises(ValueError, match="Invalid bounding-box area thresholds"):
        summarize_yolo_labels(
            tmp_path,
            classes=CLASSES,
            tiny_area_threshold=0.6,
            oversized_area_threshold=0.4,
        )
