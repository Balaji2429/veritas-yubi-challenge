"""Microbenchmark the in-process deterministic policy engine (no database/network)."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from veritas.models import ConversationIn
from veritas.policies.engine import PolicyEngine


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round((len(ordered) - 1) * p / 100))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--turns", type=int, default=8)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if args.count < 1 or args.turns < 1 or args.turns > 500:
        parser.error("count must be >= 1 and turns must be between 1 and 500")

    engine = PolicyEngine()
    template = [
        {"speaker": "customer", "text": "Please explain my application status."},
        {"speaker": "agent", "text": "Your application is being reviewed by our team."},
        {"speaker": "customer", "text": "Can you guarantee approval?"},
        {"speaker": "agent", "text": "I cannot guarantee loan approval."},
    ]
    turns = (template * ((args.turns + len(template) - 1) // len(template)))[:args.turns]
    latencies = []
    findings = 0
    started = time.perf_counter()
    for index in range(args.count):
        workload_turns = list(turns)
        # Half the workload contains a policy-triggering agent utterance.
        if index % 2 == 0:
            agent_positions = [i for i, turn in enumerate(workload_turns) if turn["speaker"] == "agent"]
            if agent_positions:
                workload_turns[agent_positions[-1]] = {
                    "speaker": "agent",
                    "text": "Your loan is guaranteed to be approved tomorrow.",
                }
        conversation = ConversationIn(
            conversation_id=f"engine-bench-{index}", agent_id="bench", turns=workload_turns
        )
        tick = time.perf_counter()
        findings += len(engine.evaluate(conversation))
        latencies.append((time.perf_counter() - tick) * 1000)
    elapsed = time.perf_counter() - started
    import os
    import platform
    report = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "logical_cpu_count": os.cpu_count(),
        },
        "mode": "in_process_deterministic_engine_only",
        "conversations": args.count,
        "turns_per_conversation": args.turns,
        "total_turns": args.count * args.turns,
        "findings": findings,
        "elapsed_seconds": round(elapsed, 4),
        "conversations_per_second": round(args.count / elapsed, 2) if elapsed else 0,
        "latency_ms": {
            "p50": round(percentile(latencies, 50), 4),
            "p95": round(percentile(latencies, 95), 4),
            "p99": round(percentile(latencies, 99), 4),
            "mean": round(statistics.mean(latencies), 4) if latencies else 0,
        },
        "limitations": "Excludes HTTP, persistence, queueing, LLM calls, transcription, and production contention.",
    }
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
