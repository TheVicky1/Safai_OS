import pytest
from src.data.statistics import compute_class_distribution, format_distribution_markdown

def test_compute_class_distribution():
    labels = [0, 0, 1, 1, 1, 2, 3, 4]
    stats = compute_class_distribution(labels, num_classes=5)
    assert stats["total_instances"] == 8
    assert stats["per_class"][0]["count"] == 2
    assert stats["per_class"][1]["count"] == 3
    assert stats["imbalance_ratio"] == 3.0 / 1.0


def test_format_distribution_markdown_numeric_labels():
    stats = compute_class_distribution([0, 0, 1, 1, 1, 2], num_classes=3)
    md = format_distribution_markdown(stats)

    assert md == "\n".join([
        "| Class | Count | Proportion |",
        "| --- | --- | --- |",
        "| 0 | 2 | 33.3% |",
        "| 1 | 3 | 50.0% |",
        "| 2 | 1 | 16.7% |",
        "",
        "- Total instances: 6",
        "- Imbalance ratio: 3.00",
    ])


def test_format_distribution_markdown_custom_class_names():
    stats = compute_class_distribution([0, 1, 1, 2], num_classes=3)
    md = format_distribution_markdown(stats, class_names={0: "plastic", 1: "organic"})

    assert "| plastic | 1 | 25.0% |" in md
    assert "| organic | 2 | 50.0% |" in md
    assert "| 2 | 1 | 25.0% |" in md
    assert "- Total instances: 4" in md
    assert "- Imbalance ratio: 2.00" in md


def test_format_distribution_markdown_zero_instances():
    stats = compute_class_distribution([], num_classes=3)
    md = format_distribution_markdown(stats)

    assert "| 0 | 0 | 0.0% |" in md
    assert "| 1 | 0 | 0.0% |" in md
    assert "| 2 | 0 | 0.0% |" in md
    assert "- Total instances: 0" in md
    assert "- Imbalance ratio: 0.00" in md

    empty_md = format_distribution_markdown({
        "total_instances": 0,
        "per_class": {},
        "imbalance_ratio": 0.0,
    })
    assert empty_md == "\n".join([
        "| Class | Count | Proportion |",
        "| --- | --- | --- |",
        "",
        "- Total instances: 0",
        "- Imbalance ratio: 0.00",
    ])


def test_format_distribution_markdown_normalizes_multiline_labels():
    stats = compute_class_distribution([0], num_classes=1)
    md = format_distribution_markdown(
        stats, class_names={0: "plastic\nmetal\r\ncan|jar"}
    )
    assert "| plastic metal can\\|jar | 1 | 100.0% |" in md
