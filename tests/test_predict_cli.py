import csv
import json
from pathlib import Path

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
        self.predict_calls = []

    def predict(self, **kwargs):
        self.predict_calls.append(kwargs)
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


def test_run_prediction_resolves_http_prefixed_file(tmp_path, monkeypatch):
    image = tmp_path / "http_sample.jpg"
    image.write_bytes(b"fake")
    monkeypatch.chdir(tmp_path)
    model = FakeYOLO("unused.pt")

    run_prediction(
        source_path="http_sample.jpg",
        weights_path="unused.pt",
        model_loader=lambda _: model,
    )

    assert model.predict_calls[0]["source"] == [str(image.resolve())]


def test_run_prediction_batches_and_exports_all_images(tmp_path, monkeypatch):
    image_dir = tmp_path / "http_batch"
    image_dir.mkdir()
    for index in range(5):
        (image_dir / f"http_{index}.jpg").write_bytes(b"fake")
    monkeypatch.chdir(tmp_path)
    model = FakeYOLO("unused.pt")
    json_file = tmp_path / "predictions.json"
    csv_file = tmp_path / "predictions.csv"

    run_prediction(
        source_path="http_batch",
        weights_path="unused.pt",
        json_out=json_file,
        csv_out=csv_file,
        model_loader=lambda _: model,
        batch_size=2,
    )

    sources_per_call = [call["source"] for call in model.predict_calls]
    assert [len(sources) for sources in sources_per_call] == [2, 2, 1]
    assert all(call.get("exist_ok") is True for call in model.predict_calls)
    assert all(Path(source).is_absolute() for sources in sources_per_call for source in sources)

    expected_images = {
        str((image_dir / f"http_{index}.jpg").resolve())
        for index in range(5)
    }
    json_records = json.loads(json_file.read_text(encoding="utf-8"))
    assert {record["image_path"] for record in json_records} == expected_images

    with csv_file.open(newline="", encoding="utf-8") as output:
        csv_records = list(csv.DictReader(output))
    assert {record["image_path"] for record in csv_records} == expected_images


def test_extract_detection_records_supports_list_names_and_empty_boxes():
    results = [
        FakeResult(
            path="a.jpg",
            names=["plastic_bottle", "metal_can"],
            boxes=FakeBoxes(cls=[1, 99], conf=[0.8, 0.4], xyxy=[[0, 0, 10, 10], [1, 1, 5, 5]]),
        ),
        FakeResult(path="b.jpg", names=["plastic_bottle"], boxes=FakeBoxes(cls=[], conf=[], xyxy=[])),
    ]
    records = extract_detection_records(results)
    assert len(records) == 3
    assert records[0]["class_name"] == "metal_can"
    assert records[1]["class_name"] == "99"
    assert records[2]["class_id"] is None


def test_run_prediction_rejects_invalid_conf_and_batch_size(tmp_path):
    img = tmp_path / "a.jpg"
    img.write_bytes(b"fake")

    with pytest.raises(ValueError, match="conf"):
        run_prediction(source_path=img, conf=1.5, model_loader=FakeYOLO)

    with pytest.raises(ValueError, match="batch_size"):
        run_prediction(source_path=img, batch_size=0, model_loader=FakeYOLO)

