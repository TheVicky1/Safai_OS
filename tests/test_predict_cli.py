import csv
import json

import pytest

from scripts.predict import collect_images, extract_detection_records, run_prediction


class FakeBoxes:
    def __init__(self, cls, conf, xyxy):
        self.cls = cls
        self.conf = conf
        self.xyxy = xyxy


class FakeResult:
    def __init__(self, path, names, boxes=None):
        self.path = path
        self.names = names
        self.boxes = boxes


class FakeYOLO:
    def __init__(self, weights_path):
        self.weights_path = weights_path
        self.last_kwargs = None

    def predict(self, **kwargs):
        self.last_kwargs = kwargs
        sources = kwargs["source"]
        if isinstance(sources, str):
            sources = [sources]

        fake_results = []
        for idx, src in enumerate(sources):
            boxes = FakeBoxes(
                cls=[0, 1],
                conf=[0.91234, 0.67891],
                xyxy=[[10, 20, 100, 120], [50, 60, 150, 180]],
            )
            fake_results.append(
                FakeResult(
                    path=src,
                    names={0: "plastic_bottle", 1: "garbage_bag"},
                    boxes=boxes if idx % 2 == 0 else None,
                )
            )
        return fake_results


def test_collect_images_directory_and_errors(tmp_path):
    (tmp_path / "b.png").write_bytes(b"img")
    (tmp_path / "a.JPG").write_bytes(b"img")
    (tmp_path / "notes.txt").write_text("ignore")

    found = collect_images(tmp_path)
    assert [path.name for path in found] == ["a.JPG", "b.png"]

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with pytest.raises(ValueError):
        collect_images(empty_dir)

    with pytest.raises(FileNotFoundError):
        collect_images(tmp_path / "missing.jpg")


def test_extract_detection_records():
    results = [
        FakeResult(
            path="sample.jpg",
            names={0: "litter"},
            boxes=FakeBoxes(cls=[0], conf=[0.85], xyxy=[[1, 2, 3, 4]]),
        )
    ]
    records = extract_detection_records(results)
    assert len(records) == 1
    assert records[0]["class_name"] == "litter"
    assert records[0]["confidence"] == 0.85
    assert records[0]["bbox_xyxy"] == [1.0, 2.0, 3.0, 4.0]


def test_run_prediction_batch_json_and_csv_export(tmp_path):
    img_dir = tmp_path / "batch"
    img_dir.mkdir()
    (img_dir / "img1.jpg").write_bytes(b"fake1")
    (img_dir / "img2.png").write_bytes(b"fake2")

    json_file = tmp_path / "out" / "preds.json"
    csv_file = tmp_path / "out" / "preds.csv"

    run_prediction(
        source_path=img_dir,
        weights_path="unused.pt",
        conf=0.3,
        json_out=json_file,
        csv_out=csv_file,
        model_loader=FakeYOLO,
    )

    assert json_file.exists()
    assert csv_file.exists()

    json_data = json.loads(json_file.read_text(encoding="utf-8"))
    assert len(json_data) == 3

    with csv_file.open(newline="", encoding="utf-8") as output:
        rows = list(csv.DictReader(output))
    assert len(rows) == 3
    assert rows[0]["class_name"] == "plastic_bottle"
