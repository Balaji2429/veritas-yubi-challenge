"""Small, dependency-free classification metrics for policy evaluation."""
from __future__ import annotations

from collections.abc import Iterable


def classification_counts(expected: Iterable[str], predicted: Iterable[str]) -> dict[str, int | float]:
    """Compute micro-averaged TP/FP/FN/TN and precision/recall/F1.

    Inputs are sets of (conversation_id, policy_id) labels encoded as strings.
    The universe is the union of observed expected and predicted labels; TN is
    therefore not useful for a huge implicit universe and is reported as zero.
    """
    truth, guess = set(expected), set(predicted)
    tp = len(truth & guess)
    fp = len(guess - truth)
    fn = len(truth - guess)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def per_policy_metrics(expected: Iterable[str], predicted: Iterable[str]) -> dict[str, dict[str, int | float]]:
    truth, guess = set(expected), set(predicted)
    policies = sorted({item.rsplit("|", 1)[-1] for item in truth | guess})
    output = {}
    for policy in policies:
        output[policy] = classification_counts(
            (item for item in truth if item.rsplit("|", 1)[-1] == policy),
            (item for item in guess if item.rsplit("|", 1)[-1] == policy),
        )
    return output
