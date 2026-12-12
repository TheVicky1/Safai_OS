#!/usr/bin/env python3
"""Unified local quality-gate runner for SafaiOS.

Runs repository quality checks (ML, backend, docs, frontend) with clear
pass/fail output and timing. Uses Python standard library only.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence


@dataclass
class Check:
    name: str
    scope: str
    command: List[str]
    cwd: Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def resolve_executable(name: str) -> str:
    resolved = shutil.which(name)
    if resolved:
        return resolved
    # On Windows, npm/npx may be resolved as npm.cmd; shutil.which handles PATHEXT.
    return name


def build_checks(root: Path, scope: str) -> List[Check]:
    py = sys.executable
    node = resolve_executable("node")
    npm = resolve_executable("npm")

    checks: List[Check] = [
        Check(
            name="ml-pytest",
            scope="ml",
            command=[py, "-m", "pytest", "tests/", "-v"],
            cwd=root,
        ),
        Check(
            name="backend-pytest",
            scope="backend",
            command=[py, "-m", "pytest", "Application/Backend/tests", "-v"],
            cwd=root,
        ),
        Check(
            name="secret-scan-tests",
            scope="docs",
            command=[node, "scripts/test-secret-scan.mjs"],
            cwd=root,
        ),
        Check(
            name="secret-scan",
            scope="docs",
            command=[node, "scripts/secret-scan.mjs"],
            cwd=root,
        ),
        Check(
            name="link-check",
            scope="docs",
            command=[node, "scripts/check-links.mjs"],
            cwd=root,
        ),
        Check(
            name="frontend-tests",
            scope="frontend",
            command=[npm, "run", "test", "--workspaces", "--if-present"],
            cwd=root / "Application",
        ),
    ]

    if scope == "all":
        return checks
    return [c for c in checks if c.scope == scope]


def format_duration(seconds: float) -> str:
    return f"{seconds:.2f}s"


def run_check(check: Check, timeout: float | None = None) -> tuple[bool, float, str]:
    start = time.perf_counter()
    cmd = list(check.command)
    try:
        # On Windows, npm/npx may be resolved as npm.cmd; shutil.which handles PATHEXT.
        if os.name == "nt":
            exe = Path(cmd[0])
            if exe.suffix.lower() in {".cmd", ".bat"}:
                cmd = ["cmd", "/c", *cmd]
        proc = subprocess.Popen(
            cmd,
            cwd=str(check.cwd),
            start_new_session=(os.name != "nt"),
        )
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # Terminate the whole process tree on timeout so descendant
            # processes (e.g. workspace test runners started by npm) do not
            # keep running after the check is aborted. Preserve normal
            # completion when no timeout occurs.
            if os.name != "nt":
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            else:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                if os.name != "nt":
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                else:
                    proc.kill()
                proc.wait()
            detail = f"timeout after {timeout}s"
            ok = False
        else:
            ok = proc.returncode == 0
            detail = f"exit={proc.returncode}"
    except FileNotFoundError as exc:
        ok = False
        detail = f"missing executable: {exc.filename}"
    except OSError as exc:
        ok = False
        detail = f"os error: {exc}"
    elapsed = time.perf_counter() - start
    return ok, elapsed, detail


def print_summary(results: Sequence[tuple[Check, bool, float, str]]) -> None:
    name_width = max((len(r[0].name) for r in results), default=4)
    scope_width = max((len(r[0].scope) for r in results), default=5)
    status_width = 6
    time_width = max((len(format_duration(r[2])) for r in results), default=4)

    header = (
        f"{'Check'.ljust(name_width)}  "
        f"{'Scope'.ljust(scope_width)}  "
        f"{'Status'.ljust(status_width)}  "
        f"{'Time'.rjust(time_width)}  "
        f"Detail"
    )
    sep = "-" * len(header)
    print()
    print(sep)
    print(header)
    print(sep)
    for check, ok, elapsed, detail in results:
        status = "PASS" if ok else "FAIL"
        print(
            f"{check.name.ljust(name_width)}  "
            f"{check.scope.ljust(scope_width)}  "
            f"{status.ljust(status_width)}  "
            f"{format_duration(elapsed).rjust(time_width)}  "
            f"{detail}"
        )
    print(sep)


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run SafaiOS local quality gates."
    )
    parser.add_argument(
        "--scope",
        choices=["all", "ml", "backend", "docs", "frontend"],
        default="all",
        help="Scope of checks to run (default: all).",
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Run quick checks only (equivalent to --scope docs).",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List selected checks without running them.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Timeout in seconds for each check command (default: no timeout).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    root = repo_root()
    scope = "docs" if args.quick else args.scope
    checks = build_checks(root, scope)

    if not checks:
        print(f"No checks configured for scope: {scope}")
        return 1

    print(f"SafaiOS quality checks (scope={scope})")
    print(f"Repo root: {root}")
    print(f"Selected checks: {len(checks)}")

    if args.list:
        for check in checks:
            cmd = " ".join(check.command)
            print(f"- [{check.scope}] {check.name}: {cmd} (cwd={check.cwd})")
        return 0

    results: List[tuple[Check, bool, float, str]] = []
    overall_ok = True

    try:
        for check in checks:
            cmd_display = " ".join(check.command)
            print()
            print(f"==> Running [{check.scope}] {check.name}")
            print(f"    cmd: {cmd_display}")
            print(f"    cwd: {check.cwd}")
            ok, elapsed, detail = run_check(check, timeout=args.timeout)
            status = "PASS" if ok else "FAIL"
            print(f"<== {check.name}: {status} ({format_duration(elapsed)}, {detail})")
            results.append((check, ok, elapsed, detail))
            if not ok:
                overall_ok = False
    except KeyboardInterrupt:
        print_summary(results)
        print()
        print("Operation interrupted by user.")
        passed = sum(1 for _, ok, _, _ in results if ok)
        failed = len(results) - passed
        total_time = sum(elapsed for _, _, elapsed, _ in results)
        print(f"Result: INTERRUPTED ({passed} passed, {failed} failed, {format_duration(total_time)} total)")
        return 130

    print_summary(results)

    passed = sum(1 for _, ok, _, _ in results if ok)
    failed = len(results) - passed
    total_time = sum(elapsed for _, _, elapsed, _ in results)
    print(f"Result: {'PASS' if overall_ok else 'FAIL'} ({passed} passed, {failed} failed, {format_duration(total_time)} total)")

    return 0 if overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
