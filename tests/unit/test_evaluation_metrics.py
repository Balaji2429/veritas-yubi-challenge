from veritas.evaluation.metrics import classification_counts, per_policy_metrics


def test_classification_metrics_are_correct():
    result = classification_counts({"a|FIN-001", "b|SEC-001"}, {"a|FIN-001", "c|SEC-001"})
    assert result["true_positives"] == 1
    assert result["false_positives"] == 1
    assert result["false_negatives"] == 1
    assert result["precision"] == 0.5
    assert result["recall"] == 0.5
    assert result["f1"] == 0.5


def test_per_policy_metrics_separate_policy_labels():
    result = per_policy_metrics({"a|FIN-001", "b|SEC-001"}, {"a|FIN-001"})
    assert result["FIN-001"]["f1"] == 1.0
    assert result["SEC-001"]["recall"] == 0.0


def test_empty_sets_return_zero_without_division_error():
    result = classification_counts([], [])
    assert result["precision"] == result["recall"] == result["f1"] == 0.0
