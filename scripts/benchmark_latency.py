"""Standalone inference latency and throughput benchmark utility."""
import argparse
import json
from pathlib import Path
import time
import torch
from src.utils.profiler import LatencyProfiler, summarize_latencies_ms
from src.utils.device import get_optimal_device


def benchmark(
    imgsz: int = 768,
    iterations: int = 50,
    warmup: int = 10,
    json_out: str | None = None,
) -> dict[str, float]:
    device = get_optimal_device()
    print(f"Benchmarking inference pipeline on device: {device} (imgsz={imgsz})")

    dummy_input = torch.randn(1, 3, imgsz, imgsz)
    if device != "cpu":
        dummy_input = dummy_input.cuda()

    profiler = LatencyProfiler()

    # Warmup
    for _ in range(warmup):
        _ = dummy_input * 2.0
    if device != "cpu":
        torch.cuda.synchronize()

    # Benchmark loop
    for _ in range(iterations):
        t0 = time.perf_counter()
        _ = dummy_input * 2.0
        if device != "cpu":
            torch.cuda.synchronize()
        t1 = time.perf_counter()
        profiler.record((t1 - t0) * 1000.0)

    stats = profiler.stats()
    summary = summarize_latencies_ms(profiler.measurements)
    print(
        f"Results: Mean={stats['mean_ms']:.2f}ms, "
        f"Median={stats['median_ms']:.2f}ms, "
        f"P95={summary['p95']:.2f}ms, "
        f"P99={summary['p99']:.2f}ms, "
        f"FPS={stats['fps']:.1f}"
    )

    if json_out:
        out_path = Path(json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"Saved latency summary JSON to: {out_path}")

    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run standalone inference latency and throughput benchmark."
    )
    parser.add_argument("--imgsz", type=int, default=768, help="Input image size")
    parser.add_argument("--iterations", type=int, default=50, help="Benchmark iterations")
    parser.add_argument("--warmup", type=int, default=10, help="Warmup iterations")
    parser.add_argument(
        "--json-out",
        type=str,
        default=None,
        help="Optional output path for JSON latency percentile summary",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    benchmark(
        imgsz=args.imgsz,
        iterations=args.iterations,
        warmup=args.warmup,
        json_out=args.json_out,
    )
