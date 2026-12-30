"""Dataset class distribution and imbalance analysis."""
from __future__ import annotations

from typing import List, Dict, Any
from collections import Counter

def compute_class_distribution(annotations: List[int], num_classes: int = 5) -> Dict[str, Any]:
    """Computes count, proportion, and imbalance metrics across class IDs."""
    total = len(annotations)
    counts = Counter(annotations)
    distribution = {}

    for c in range(num_classes):
        cnt = counts.get(c, 0)
        prop = cnt / total if total > 0 else 0.0
        distribution[c] = {"count": cnt, "proportion": prop}

    max_cnt = max(counts.values()) if counts else 0
    min_cnt = min(counts.values()) if counts else 0
    imbalance_ratio = max_cnt / min_cnt if min_cnt > 0 else 0.0

    return {
        "total_instances": total,
        "per_class": distribution,
        "imbalance_ratio": imbalance_ratio
    }


def format_distribution_markdown(
    summary: Dict[str, Any],
    class_names: Dict[int, str] | None = None,
) -> str:
    """Format a class distribution summary dictionary as a Markdown table."""
    total_instances = int(summary.get("total_instances", 0) or 0)
    imbalance_ratio = float(summary.get("imbalance_ratio", 0.0) or 0.0)
    per_class = summary.get("per_class") or {}

    lines = [
        "| Class | Count | Proportion |",
        "| --- | --- | --- |",
    ]

    try:
        items = sorted(per_class.items(), key=lambda item: item[0])
    except TypeError:
        items = list(per_class.items())

    for class_id, entry in items:
        raw_label = (
            str(class_names[class_id])
            if class_names is not None and class_id in class_names
            else str(class_id)
        )
        label = (
            raw_label.replace("\r\n", " ")
            .replace("\n", " ")
            .replace("\r", " ")
            .replace("|", r"\|")
        )
        count = int(entry.get("count") or 0)
        if "proportion" in entry:
            proportion = float(entry["proportion"])
        else:
            proportion = count / total_instances if total_instances > 0 else 0.0
        lines.append(f"| {label} | {count} | {proportion * 100:.1f}% |")

    lines.append("")
    lines.append(f"- Total instances: {total_instances}")
    lines.append(f"- Imbalance ratio: {imbalance_ratio:.2f}")
    return "\n".join(lines)
