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
EXPORT_FIELDS = ["image_path", "class_id", "class_name", "confidence", "bbox_xyxy"]


def collect_images(source_path):
    source = Path(source_path)
    if not source.exists():
        raise FileNotFoundError(f"Source path not found: {source}")

    if source.is_file():
        if source.suffix.lower() not in IMAGE_SUFFIXES:
            raise ValueError(f"Unsupported image file: {source}")
        return [source]

    images = sorted(
        (path for path in source.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES),
        key=lambda path: path.name.lower(),
    )
    if not images:
        raise ValueError(f"No supported images found in: {source}")
    return images


def _as_list(value):
    if hasattr(value, "tolist"):
        value = value.tolist()
    return value


def extract_detection_records(results):
    records = []
    for result in results:
        boxes = result.boxes
        if boxes is None:
            records.append(
                {
                    "image_path": str(result.path),
                    "class_id": None,
                    "class_name": None,
                    "confidence": None,
                    "bbox_xyxy": None,
                }
            )
            continue

        class_ids = _as_list(boxes.cls)
        if not class_ids:
            records.append(
                {
                    "image_path": str(result.path),
                    "class_id": None,
                    "class_name": None,
                    "confidence": None,
                    "bbox_xyxy": None,
                }
            )
            continue

        confidences = _as_list(boxes.conf)
        coordinates = _as_list(boxes.xyxy)
        for class_id, confidence, bbox in zip(class_ids, confidences, coordinates):
            class_id = int(class_id)
            names = result.names
            class_name = names[class_id] if isinstance(names, (list, tuple)) else names[class_id]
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
):
    print("=== SafaiOS Waste Predictor ===")
    print(f"Loading weights: {weights_path}")
    print(f"Processing source: {source_path}")

    images = collect_images(source_path)
    model = _load_model(weights_path, model_loader)
    results = model.predict(
        source=[str(image) for image in images],
        conf=conf,
        save=True,
        project="reports",
        name="predictions",
    )
    records = extract_detection_records(results)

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
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SafaiOS Predictor")
    parser.add_argument("--source", required=True, help="Path to image or directory")
    parser.add_argument("--weights", default=DEFAULT_WEIGHTS)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--json-out", help="Optional path for JSON detections")
    parser.add_argument("--csv-out", help="Optional path for CSV detections")
    args = parser.parse_args()

    run_prediction(args.source, args.weights, args.conf, args.json_out, args.csv_out)
