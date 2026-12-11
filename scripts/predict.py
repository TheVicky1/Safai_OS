"""
SafaiOS Single Image / Directory Inference Script
Runs inference on unseen images and visualizes bounding boxes, classes, and confidence scores.
"""
import argparse
import csv
import json
from pathlib import Path


IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
DEFAULT_WEIGHTS = "models/checkpoints/safaios_baseline/weights/best.pt"
DEFAULT_BATCH_SIZE = 16
EXPORT_FIELDS = ["image_path", "class_id", "class_name", "confidence", "bbox_xyxy"]


def collect_images(source_path):
    source = Path(source_path)
    if not source.exists():
        raise FileNotFoundError(f"Source path not found: {source}")

    if source.is_file():
        if source.suffix.lower() not in IMAGE_SUFFIXES:
            raise ValueError(f"Unsupported image file: {source}")
        return [source.resolve()]

    images = sorted(
        (
            path.resolve()
            for path in source.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
        ),
        key=lambda path: path.name.lower(),
    )
    if not images:
        raise ValueError(f"No supported images found in: {source}")
    return images


def _chunk_items(items, batch_size):
    if batch_size < 1:
        raise ValueError(f"batch_size must be >= 1, got {batch_size}")
    return [items[i : i + batch_size] for i in range(0, len(items), batch_size)]


def _as_list(value):
    if hasattr(value, "tolist"):
        value = value.tolist()
    return value


def _empty_record(image_path):
    return {
        "image_path": str(image_path),
        "class_id": None,
        "class_name": None,
        "confidence": None,
        "bbox_xyxy": None,
    }


def _resolve_class_name(names, class_id):
    if isinstance(names, (list, tuple)):
        return names[class_id] if 0 <= class_id < len(names) else str(class_id)
    if isinstance(names, dict):
        return names.get(class_id, str(class_id))
    return str(class_id)


def extract_detection_records(results):
    records = []
    for result in results:
        boxes = result.boxes
        class_ids = _as_list(boxes.cls) if boxes is not None else []
        if not class_ids:
            records.append(_empty_record(result.path))
            continue

        confidences = _as_list(boxes.conf)
        coordinates = _as_list(boxes.xyxy)
        for class_id, confidence, bbox in zip(class_ids, confidences, coordinates):
            class_id = int(class_id)
            class_name = _resolve_class_name(result.names, class_id)
            records.append(
                {
                    "image_path": str(result.path),
                    "class_id": class_id,
                    "class_name": str(class_name),
                    "confidence": float(confidence),
                    "bbox_xyxy": [float(coordinate) for coordinate in _as_list(bbox)],
                }
            )
    return records


def _load_model(weights_path, model_loader):
    if model_loader is not None:
        return model_loader(str(weights_path))

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise ImportError("Ultralytics is not installed.") from exc

    weights = Path(weights_path)
    if not weights.exists():
        raise FileNotFoundError(f"Weights file not found at {weights_path}. Train the model first.")
    return YOLO(str(weights))


def run_prediction(
    source_path,
    weights_path=DEFAULT_WEIGHTS,
    conf=0.25,
    json_out=None,
    csv_out=None,
    model_loader=None,
    batch_size=DEFAULT_BATCH_SIZE,
):
    if not 0.0 <= conf <= 1.0:
        raise ValueError(f"conf must be between 0.0 and 1.0, got {conf}")

    print("=== SafaiOS Waste Predictor ===")
    print(f"Loading weights: {weights_path}")
    print(f"Processing source: {source_path}")

    images = collect_images(source_path)
    model = _load_model(weights_path, model_loader)
    batches = _chunk_items(images, batch_size)

    all_results = []
    for batch in batches:
        batch_results = model.predict(
            source=[str(image) for image in batch],
            conf=conf,
            save=True,
            project="reports",
            name="predictions",
            exist_ok=True,
        )
        all_results.extend(batch_results)

    records = extract_detection_records(all_results)

    if json_out is not None:
        json_path = Path(json_out)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        with json_path.open("w", encoding="utf-8") as output:
            json.dump(records, output, indent=2)

    if csv_out is not None:
        csv_path = Path(csv_out)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=EXPORT_FIELDS)
            writer.writeheader()
            for record in records:
                row = record.copy()
                if row["bbox_xyxy"] is not None:
                    row["bbox_xyxy"] = json.dumps(row["bbox_xyxy"])
                writer.writerow(row)

    print("Prediction complete. Results saved in reports/predictions")
    return all_results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SafaiOS Predictor")
    parser.add_argument("--source", required=True, help="Path to image or directory")
    parser.add_argument("--weights", default=DEFAULT_WEIGHTS)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--json-out", help="Optional path for JSON detections")
    parser.add_argument("--csv-out", help="Optional path for CSV detections")
    args = parser.parse_args()

    run_prediction(
        args.source,
        args.weights,
        args.conf,
        args.json_out,
        args.csv_out,
        batch_size=args.batch_size,
    )
