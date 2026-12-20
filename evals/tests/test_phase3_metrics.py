"""Tiny metric-unit fixtures only. Never reads or imports the held-out evaluation corpus."""
import socket

import pytest

from evals.metrics.phase3 import deepeval_ranking_metric, deferred_semantic_metrics, ranking_scores


def test_precision_recall_mrr_and_graded_ndcg_hand_arithmetic():
    result = ranking_scores(["x", "a", "b"], {"x": 0, "a": 3, "b": 1}, 5)
    assert result["precision_at_5"] == 2 / 5
    assert result["recall_at_5"] == 1
    assert result["mrr_at_10"] == 1 / 2
    assert 0 < result["ndcg_at_10"] < 1
    assert ranking_scores(["a", "b"], {"a": 3, "b": 1}, 5)["ndcg_at_10"] == pytest.approx(1)


def test_duplicates_consume_rank_slots_but_never_add_relevance():
    result = ranking_scores(["a", "a", "b"], {"a": 1, "b": 1}, 3)
    assert result["precision_at_3"] == 2 / 3
    assert result["recall_at_3"] == 1
    assert result["ndcg_at_10"] < 1


def test_empty_no_answer_missing_and_unknown_judgments():
    assert ranking_scores([], {"a": 1})["recall_at_5"] == 0
    assert ranking_scores([], {})["recall_at_5"] is None
    assert ranking_scores([], {})["precision_at_5"] == 0
    assert ranking_scores([], None)["status"] == "BLOCKED"
    assert ranking_scores(["unknown"], {"a": 1})["status"] == "BLOCKED"
    assert deferred_semantic_metrics()["status"] == "BLOCKED"


def test_invalid_grades_and_depth_are_rejected():
    with pytest.raises(ValueError):
        ranking_scores([], {"a": float("nan")})
    with pytest.raises(ValueError):
        ranking_scores([], {"a": -1})
    with pytest.raises(ValueError):
        ranking_scores([], {}, 0)


def test_deepeval_adapter_is_keyless_and_never_opens_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("metric attempted network access")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    try:
        from deepeval.test_case import LLMTestCase
    except ImportError:
        pytest.skip("install evaluation requirements in a separate environment")
    metric = deepeval_ranking_metric("precision_at_5")
    case = LLMTestCase(input="metric-unit fixture", actual_output="not graded",
                       metadata={"retrieved_ids": ["b", "a"], "judgments": {"a": 1, "b": 0}})
    assert metric.measure(case) == 1 / 5
    assert metric.is_successful() and metric.evaluation_cost == 0
    # No implicit success for missing labels or unapproved graded-metric mode.
    case.metadata = {}
    assert metric.measure(case) is None and not metric.is_successful()
