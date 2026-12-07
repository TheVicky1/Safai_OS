"""
SafaiOS Comprehensive Dataset Audit & Quality Inspection Pipeline
Inspects data/training, data/validation, data/test_locked, data/india_real_world for image integrity,
bounding box coordinate range [0.0, 1.0], zero-area boxes, MD5 duplicate hashes, sequence leakage,
class distributions, empty label files, and bounding-box area sanity checks.
"""
import argparse
import hashlib
import math
from pathlib import Path

import yaml
from PIL import Image

TINY_BOX_AREA_THRESHOLD = 0.001
OVERSIZED_BOX_AREA_THRESHOLD = 0.95


def _validate_area_thresholds(tiny_area_threshold, oversized_area_threshold):
    if (
        not math.isfinite(tiny_area_threshold)
        or not math.isfinite(oversized_area_threshold)
        or tiny_area_threshold < 0.0
        or oversized_area_threshold < tiny_area_threshold
    ):
        raise ValueError(
            "Invalid bounding-box area thresholds: require finite values with "
            "0.0 <= tiny_area_threshold <= oversized_area_threshold."
        )


def summarize_yolo_labels(
    label_source,
    classes=None,
    tiny_area_threshold=TINY_BOX_AREA_THRESHOLD,
    oversized_area_threshold=OVERSIZED_BOX_AREA_THRESHOLD,
):
    """Parse YOLO .txt label files and return class counts, empty files, and bbox area outliers."""
    _validate_area_thresholds(tiny_area_threshold, oversized_area_threshold)
    if isinstance(label_source, (str, Path)):
        label_paths = sorted(Path(label_source).glob("*.txt"))
    else:
        label_paths = [Path(p) for p in label_source]

    class_counts = {int(c_id): 0 for c_id in classes.keys()} if classes is not None else {}
    summary = {
        "total_labels": 0,
        "total_boxes": 0,
        "empty_label_files": [],
        "invalid_label_files": [],
        "zero_area_boxes": [],
        "out_of_bound_boxes": [],
        "tiny_boxes": [],
        "oversized_boxes": [],
        "class_counts": class_counts,
        "box_size_distribution": {
            "small (<32x32)": 0,
            "medium (32x32 to 96x96)": 0,
            "large (>96x96)": 0,
        },
        "bbox_area_stats": {"min": 0.0, "max": 0.0, "mean": 0.0},
    }

    areas = []

    for lbl_path in label_paths:
        summary["total_labels"] += 1
        with open(lbl_path, "r", encoding="utf-8") as lf:
            lines = lf.readlines()

        non_empty_lines = [
            (line_idx, line.strip())
            for line_idx, line in enumerate(lines)
            if line.strip()
        ]
        if not non_empty_lines:
            summary["empty_label_files"].append(str(lbl_path))
            continue

        for line_idx, stripped in non_empty_lines:
            parts = stripped.split()
            if len(parts) != 5:
                summary["invalid_label_files"].append(
                    {"path": str(lbl_path), "line": line_idx, "content": stripped}
                )
                continue

            try:
                c_id = int(parts[0])
                x_c = float(parts[1])
                y_c = float(parts[2])
                w = float(parts[3])
                h = float(parts[4])
            except ValueError:
                summary["invalid_label_files"].append(
                    {"path": str(lbl_path), "line": line_idx, "content": stripped}
                )
                continue

            if not all(math.isfinite(v) for v in (x_c, y_c, w, h)):
                summary["invalid_label_files"].append(
                    {"path": str(lbl_path), "line": line_idx, "content": stripped}
                )
                continue

            if classes is not None and c_id not in classes:
                summary["invalid_label_files"].append(
                    {"path": str(lbl_path), "error": f"Unknown class ID {c_id}"}
                )
                continue

            if w <= 0.0 or h <= 0.0:
                summary["zero_area_boxes"].append(
                    {"path": str(lbl_path), "line": line_idx, "bbox": [x_c, y_c, w, h]}
                )
                continue

            if not (0.0 <= x_c <= 1.0 and 0.0 <= y_c <= 1.0 and 0.0 < w <= 1.0 and 0.0 < h <= 1.0):
                summary["out_of_bound_boxes"].append(
                    {"path": str(lbl_path), "line": line_idx, "bbox": [x_c, y_c, w, h]}
                )

            norm_area = w * h
            areas.append(norm_area)

            if norm_area < tiny_area_threshold:
                summary["tiny_boxes"].append(
                    {
                        "path": str(lbl_path),
                        "line": line_idx,
                        "class_id": c_id,
                        "bbox": [x_c, y_c, w, h],
                        "area": norm_area,
                    }
                )
            elif norm_area > oversized_area_threshold:
                summary["oversized_boxes"].append(
                    {
                        "path": str(lbl_path),
                        "line": line_idx,
                        "class_id": c_id,
                        "bbox": [x_c, y_c, w, h],
                        "area": norm_area,
                    }
                )

            summary["total_boxes"] += 1
            summary["class_counts"][c_id] = summary["class_counts"].get(c_id, 0) + 1

            pix_w, pix_h = w * 640, h * 640
            pix_area = pix_w * pix_h
            if pix_area < 32 * 32:
                summary["box_size_distribution"]["small (<32x32)"] += 1
            elif pix_area <= 96 * 96:
                summary["box_size_distribution"]["medium (32x32 to 96x96)"] += 1
            else:
                summary["box_size_distribution"]["large (>96x96)"] += 1

    if areas:
        summary["bbox_area_stats"] = {
            "min": min(areas),
            "max": max(areas),
            "mean": sum(areas) / len(areas),
        }

    return summary


def audit_dataset(
    data_dir="data",
    config_path="configs/dataset.yaml",
    check_boxes=False,
    tiny_area_threshold=TINY_BOX_AREA_THRESHOLD,
    oversized_area_threshold=OVERSIZED_BOX_AREA_THRESHOLD,
):
    _validate_area_thresholds(tiny_area_threshold, oversized_area_threshold)
    print("==================================================")
    print("  SafaiOS Dataset Audit & Quality Inspection")
    print("==================================================")

    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    classes = cfg["names"]
    num_classes = len(classes)
    print(f"Loaded Taxonomy ({num_classes} classes): {classes}")

    data_path = Path(data_dir)
    target_splits = {
        "training": data_path / "training",
        "validation": data_path / "validation",
        "test_locked": data_path / "test_locked",
        "india_real_world": data_path / "india_real_world",
    }

    report = {
        "total_images": 0,
        "total_labels": 0,
        "total_boxes": 0,
        "corrupt_images": [],
        "empty_label_files": [],
        "invalid_label_files": [],
        "zero_area_boxes": [],
        "out_of_bound_boxes": [],
        "tiny_boxes": [],
        "oversized_boxes": [],
        "duplicate_image_hashes": {},
        "split_leakage_detected": [],
        "class_counts": {c_id: 0 for c_id in classes.keys()},
        "box_size_distribution": {
            "small (<32x32)": 0,
            "medium (32x32 to 96x96)": 0,
            "large (>96x96)": 0,
        },
        "bbox_area_stats": {"min": 0.0, "max": 0.0, "mean": 0.0},
        "split_counts": {},
    }

    split_hashes = {}
    all_areas = []

    for split_name, split_path in target_splits.items():
        img_dir = split_path / "images"
        lbl_dir = split_path / "labels"

        split_hashes[split_name] = set()

        if not img_dir.exists():
            print(f"Directory '{img_dir}' does not exist.")
            continue

        image_files = (
            list(img_dir.glob("*.jpg"))
            + list(img_dir.glob("*.png"))
            + list(img_dir.glob("*.jpeg"))
        )
        print(f"\n--- Auditing Split: {split_name.upper()} ({len(image_files)} images) ---")

        split_img_cnt = 0
        split_label_paths = []

        for img_path in image_files:
            report["total_images"] += 1
            split_img_cnt += 1

            # 1. Image Integrity & Resolution Check
            try:
                with Image.open(img_path) as img:
                    img.verify()
                with Image.open(img_path) as img:
                    _width, _height = img.size

                    with open(img_path, "rb") as f:
                        file_hash = hashlib.md5(f.read()).hexdigest()
                        split_hashes[split_name].add(file_hash)

                        if file_hash in report["duplicate_image_hashes"]:
                            report["duplicate_image_hashes"][file_hash].append(str(img_path))
                        else:
                            report["duplicate_image_hashes"][file_hash] = [str(img_path)]
            except Exception as e:
                report["corrupt_images"].append({"path": str(img_path), "error": str(e)})
                continue

            # 2. Annotation Verification
            lbl_path = lbl_dir / f"{img_path.stem}.txt"
            if not lbl_path.exists():
                report["invalid_label_files"].append(
                    {"path": str(lbl_path), "error": "Missing label file"}
                )
                continue

            split_label_paths.append(lbl_path)

        split_summary = summarize_yolo_labels(
            split_label_paths,
            classes=classes,
            tiny_area_threshold=tiny_area_threshold,
            oversized_area_threshold=oversized_area_threshold,
        )

        report["total_labels"] += split_summary["total_labels"]
        report["total_boxes"] += split_summary["total_boxes"]
        report["empty_label_files"].extend(split_summary["empty_label_files"])
        report["invalid_label_files"].extend(split_summary["invalid_label_files"])
        report["zero_area_boxes"].extend(split_summary["zero_area_boxes"])
        report["out_of_bound_boxes"].extend(split_summary["out_of_bound_boxes"])
        report["tiny_boxes"].extend(split_summary["tiny_boxes"])
        report["oversized_boxes"].extend(split_summary["oversized_boxes"])

        for c_id, cnt in split_summary["class_counts"].items():
            report["class_counts"][c_id] = report["class_counts"].get(c_id, 0) + cnt
        for size_cat, cnt in split_summary["box_size_distribution"].items():
            report["box_size_distribution"][size_cat] += cnt

        if split_summary["total_boxes"] > 0:
            all_areas.append(
                (
                    split_summary["total_boxes"],
                    split_summary["bbox_area_stats"]["min"],
                    split_summary["bbox_area_stats"]["max"],
                    split_summary["bbox_area_stats"]["mean"],
                )
            )

        report["split_counts"][split_name] = {
            "images": split_img_cnt,
            "boxes": split_summary["total_boxes"],
        }

    if all_areas:
        total_box_count = sum(item[0] for item in all_areas)
        report["bbox_area_stats"] = {
            "min": min(item[1] for item in all_areas),
            "max": max(item[2] for item in all_areas),
            "mean": sum(item[0] * item[3] for item in all_areas) / total_box_count,
        }

    # 3. Data Leakage Verification
    for s1 in ["training", "validation", "test_locked", "india_real_world"]:
        for s2 in ["training", "validation", "test_locked", "india_real_world"]:
            if s1 < s2:
                leak = split_hashes[s1].intersection(split_hashes[s2])
                if leak:
                    report["split_leakage_detected"].append(
                        f"{s1.upper()} <-> {s2.upper()} Leakage: {len(leak)} hashes"
                    )

    # Output Audit Report Summary
    print("\n==================================================")
    print("  EMPIRICAL AUDIT SUMMARY RESULTS")
    print("==================================================")
    print(f"Total Images Inspected:       {report['total_images']}")
    print(f"Total Label Files Inspected:  {report['total_labels']}")
    print(f"Empty Label Files:            {len(report['empty_label_files'])}")
    print(f"Total Bounding Boxes:         {report['total_boxes']}")
    print(f"Corrupt Images Found:         {len(report['corrupt_images'])}")
    print(f"Invalid Label Files:          {len(report['invalid_label_files'])}")
    print(f"Zero-Area Boxes:              {len(report['zero_area_boxes'])}")
    print(f"Out-of-Bound BBoxes:          {len(report['out_of_bound_boxes'])}")
    print(f"Tiny Boxes (< {tiny_area_threshold}):       {len(report['tiny_boxes'])}")
    print(f"Oversized Boxes (> {oversized_area_threshold}):   {len(report['oversized_boxes'])}")
    print(f"Split Leakage Issues:         {len(report['split_leakage_detected'])}")

    duplicates = {k: v for k, v in report["duplicate_image_hashes"].items() if len(v) > 1}
    print(f"Duplicate Image Clusters:     {len(duplicates)}")

    print("\n--- Per-Split Image and Box Breakdown ---")
    for sp_name, cnts in report["split_counts"].items():
        print(f"  {sp_name:20s}: {cnts['images']:6d} images | {cnts['boxes']:6d} boxes")

    print("\n--- Per-Class Bounding Box Distribution ---")
    total_boxes = report["total_boxes"]
    for c_id, c_name in classes.items():
        count = report["class_counts"].get(c_id, 0)
        pct = (count / total_boxes * 100.0) if total_boxes > 0 else 0.0
        print(f"  [{c_id}] {c_name:25s}: {count:6d} boxes ({pct:5.1f}%)")

    print("\n--- Bounding Box Size Distribution (at 640x640) ---")
    for size_cat, count in report["box_size_distribution"].items():
        print(f"  {size_cat:25s}: {count:6d} boxes")

    print("\n--- Bounding Box Area Sanity Summary (Normalized) ---")
    stats = report["bbox_area_stats"]
    print(
        f"  Area range: min={stats['min']:.6f}, mean={stats['mean']:.6f}, max={stats['max']:.6f}"
    )
    if report["empty_label_files"]:
        print(
            f"  [WARNING] Found {len(report['empty_label_files'])} empty label file(s)."
        )
    if report["tiny_boxes"]:
        print(
            f"  [WARNING] Found {len(report['tiny_boxes'])} tiny box(es) with area < {tiny_area_threshold}."
        )
    if report["oversized_boxes"]:
        print(
            f"  [WARNING] Found {len(report['oversized_boxes'])} oversized box(es) with area > {oversized_area_threshold}."
        )

    if check_boxes:
        for item in report["tiny_boxes"]:
            print(
                f"    - Tiny box in {item['path']}:{item['line'] + 1} "
                f"(class {item['class_id']}, area={item['area']:.6f})"
            )
        for item in report["oversized_boxes"]:
            print(
                f"    - Oversized box in {item['path']}:{item['line'] + 1} "
                f"(class {item['class_id']}, area={item['area']:.6f})"
            )

    return report


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Inspect SafaiOS YOLO dataset splits, class distribution, and bounding-box areas."
    )
    parser.add_argument("--data-dir", default="data", help="Path to dataset root directory.")
    parser.add_argument(
        "--config",
        default="configs/dataset.yaml",
        help="Path to YOLO dataset YAML config.",
    )
    parser.add_argument(
        "--check-boxes",
        action="store_true",
        help="Print detailed per-box warnings for tiny and oversized bounding boxes.",
    )
    parser.add_argument(
        "--tiny-threshold",
        type=float,
        default=TINY_BOX_AREA_THRESHOLD,
        help="Normalized area threshold below which a box is flagged as tiny.",
    )
    parser.add_argument(
        "--oversized-threshold",
        type=float,
        default=OVERSIZED_BOX_AREA_THRESHOLD,
        help="Normalized area threshold above which a box is flagged as oversized.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    audit_dataset(
        data_dir=args.data_dir,
        config_path=args.config,
        check_boxes=args.check_boxes,
        tiny_area_threshold=args.tiny_threshold,
        oversized_area_threshold=args.oversized_threshold,
    )
