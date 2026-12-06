"""Run the repeatable local validation suite and save a machine-readable report.

This script deliberately does not run the HTTP load test: that requires a
separately running API server and must be measured on the target host.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(label: str, command: list[str], env: dict[str, str]) -> dict:
    result = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)
    record = {
        "name": label,
        "command": command,
        "returncode": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }
    if result.returncode:
        raise RuntimeError(f"{label} failed (exit {result.returncode}):\n{result.stdout}\n{result.stderr}")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark-count", type=int, default=5000)
    parser.add_argument("--benchmark-turns", type=int, default=8)
    parser.add_argument("--output", type=Path, default=ROOT / "benchmarks" / "final_validation.json")
    args = parser.parse_args()
    if args.benchmark_count < 1 or args.benchmark_turns < 1:
        parser.error("benchmark count and turns must be positive")

    env = os.environ.copy()
    env.setdefault("VERITAS_DB_PATH", str(ROOT / ".validation" / "veritas-validation.db"))
    steps = [
        run("automated_tests", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], env),
        run("labeled_development_evaluation", [sys.executable, "scripts/evaluate.py"], env),
        run("deterministic_engine_microbenchmark", [
            sys.executable, "scripts/benchmark_engine.py",
            "--count", str(args.benchmark_count), "--turns", str(args.benchmark_turns),
        ], env),
    ]
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "scope_warning": (
            "This report covers local automated tests, the included hand-labeled development set, "
            "and an in-process deterministic-engine microbenchmark. It is not an end-to-end "
            "capacity test or evidence of production accuracy."
        ),
        "steps": steps,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "steps": [
        {"name": step["name"], "returncode": step["returncode"]} for step in steps
    ]}, indent=2))


if __name__ == "__main__":
    main()
