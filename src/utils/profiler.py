"""Latency and throughput profiling timer using Python standard library."""
from contextlib import contextmanager
from typing import List, Dict, Iterator
import math
import time


def _percentile(sorted_samples: List[float], quantile: float) -> float:
    n = len(sorted_samples)
    idx = min(n - 1, int(math.ceil(quantile * n)) - 1)
    return float(sorted_samples[max(0, idx)])


def summarize_latencies_ms(samples: List[float]) -> Dict[str, float]:
    """Summarize latency samples (in milliseconds) into key distribution metrics."""
    if not samples:
        raise ValueError("Latency samples list must not be empty.")

    sorted_m = sorted(float(x) for x in samples)
    n = len(sorted_m)
    mean_ms = sum(sorted_m) / n
    p50_ms = (
        sorted_m[n // 2]
        if n % 2 != 0
        else (sorted_m[n // 2 - 1] + sorted_m[n // 2]) / 2.0
    )

    return {
        "min": sorted_m[0],
        "mean": mean_ms,
        "p50": p50_ms,
        "p95": _percentile(sorted_m, 0.95),
        "p99": _percentile(sorted_m, 0.99),
        "max": sorted_m[-1],
    }


class LatencyProfiler:
    def __init__(self):
        self.measurements: List[float] = []

    def record(self, elapsed_ms: float) -> None:
        self.measurements.append(elapsed_ms)

    def reset(self) -> None:
        """Clear all recorded latency measurements."""
        self.measurements.clear()

    @contextmanager
    def track(self) -> Iterator[None]:
        """Measure elapsed wall time for a code block in milliseconds."""
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.record(elapsed_ms)

    def stats(self) -> Dict[str, float]:
        if not self.measurements:
            return {
                "count": 0,
                "mean_ms": 0.0,
                "median_ms": 0.0,
                "p95_ms": 0.0,
                "p99_ms": 0.0,
                "fps": 0.0,
            }

        summary = summarize_latencies_ms(self.measurements)
        mean_ms = summary["mean"]
        return {
            "count": len(self.measurements),
            "mean_ms": mean_ms,
            "median_ms": summary["p50"],
            "p95_ms": summary["p95"],
            "p99_ms": summary["p99"],
            "fps": 1000.0 / mean_ms if mean_ms > 0 else 0.0,
        }
