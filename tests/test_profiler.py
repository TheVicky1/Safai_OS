import json
import time
import pytest
from src.utils.profiler import LatencyProfiler, summarize_latencies_ms


def test_latency_profiler():
    prof = LatencyProfiler()
    for val in [10.0, 12.0, 15.0, 20.0, 25.0]:
        prof.record(val)

    stats = prof.stats()
    assert stats["count"] == 5
    assert stats["mean_ms"] == pytest.approx(16.4)
    assert stats["median_ms"] == pytest.approx(15.0)
    assert stats["fps"] == pytest.approx(1000.0 / 16.4)


def test_latency_profiler_reset():
    prof = LatencyProfiler()
    prof.record(10.0)
    prof.record(20.0)
    assert prof.stats()["count"] == 2

    prof.reset()
    assert prof.measurements == []
    assert prof.stats() == {
        "count": 0,
        "mean_ms": 0.0,
        "median_ms": 0.0,
        "p95_ms": 0.0,
        "p99_ms": 0.0,
        "fps": 0.0,
    }


def test_latency_profiler_track_records_positive_elapsed_ms():
    prof = LatencyProfiler()
    with prof.track():
        time.sleep(0.005)

    stats = prof.stats()
    assert stats["count"] == 1
    assert prof.measurements[0] > 0.0
    assert stats["mean_ms"] > 0.0


def test_latency_profiler_track_records_on_exception():
    prof = LatencyProfiler()
    with pytest.raises(RuntimeError, match="boom"):
        with prof.track():
            raise RuntimeError("boom")

    assert len(prof.measurements) == 1
    assert prof.measurements[0] >= 0.0


def test_summarize_latencies_ms_deterministic():
    samples = [float(x) for x in range(100, 0, -1)]
    summary = summarize_latencies_ms(samples)

    assert set(summary.keys()) == {"min", "mean", "p50", "p95", "p99", "max"}
    assert summary["min"] == pytest.approx(1.0)
    assert summary["mean"] == pytest.approx(50.5)
    assert summary["p50"] == pytest.approx(50.5)
    assert summary["p95"] == pytest.approx(95.0)
    assert summary["p99"] == pytest.approx(99.0)
    assert summary["max"] == pytest.approx(100.0)


def test_summarize_latencies_ms_single_element():
    summary = summarize_latencies_ms([14.25])
    assert summary == {
        "min": 14.25,
        "mean": 14.25,
        "p50": 14.25,
        "p95": 14.25,
        "p99": 14.25,
        "max": 14.25,
    }


def test_summarize_latencies_ms_empty_raises():
    with pytest.raises(ValueError, match="must not be empty"):
        summarize_latencies_ms([])


def test_benchmark_json_out(tmp_path):
    pytest.importorskip("torch")
    from scripts.benchmark_latency import benchmark

    output_file = tmp_path / "reports" / "latency_summary.json"
    summary = benchmark(imgsz=32, iterations=5, warmup=1, json_out=str(output_file))

    assert output_file.exists()
    loaded = json.loads(output_file.read_text(encoding="utf-8"))
    assert loaded == summary
    assert set(loaded.keys()) == {"min", "mean", "p50", "p95", "p99", "max"}
