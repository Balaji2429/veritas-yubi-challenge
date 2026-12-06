"""Evaluate deterministic policy findings against a small labeled case set."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from veritas.evaluation.metrics import classification_counts, per_policy_metrics
from veritas.models import ConversationIn
from veritas.policies.engine import PolicyEngine


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "data" / "evaluation_cases.json")
    args = parser.parse_args()
    cases = json.loads(args.dataset.read_text(encoding="utf-8"))
    engine = PolicyEngine()
    expected: set[str] = set()
    predicted: set[str] = set()
    for case in cases:
        turns = [{"speaker": speaker, "text": text} for speaker, text in case["turns"]]
        conversation = ConversationIn(
            conversation_id=case["id"], agent_id="evaluation-agent", turns=turns
        )
        expected.update(f'{case["id"]}|{policy}' for policy in case["expected"])
        predicted.update(f'{case["id"]}|{finding.policy_id}' for finding in engine.evaluate(conversation))
    report = {
        "dataset": str(args.dataset),
        "conversations": len(cases),
        "expected_findings": len(expected),
        "predicted_findings": len(predicted),
        "micro": classification_counts(expected, predicted),
        "per_policy": per_policy_metrics(expected, predicted),
        "warning": "Small, hand-labeled development set; metrics are diagnostic, not a claim of production accuracy.",
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
