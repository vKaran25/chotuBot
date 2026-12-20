"""Reason-coded fallback and bounded worker recovery without models or network."""
import threading

import pytest

from app.rag.rerank import (
    LocalReranker, RerankerBusy, RerankerInputError, RerankerMalformedOutput, RerankerUnavailable,
)
from tests.test_p3_retrieval import client, hit, service, upload


@pytest.mark.parametrize("failure", [
    RerankerInputError("PRIVATE"), RerankerUnavailable("PRIVATE"), RerankerMalformedOutput("PRIVATE"),
])
def test_failed_request_does_not_poison_next_valid_query(tmp_path, monkeypatch, failure):
    reranker = LocalReranker(tmp_path, "synthetic")
    outcomes = iter([failure, [2.0]])

    def score(*args):
        result = next(outcomes)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(reranker, "_score", score)
    try:
        with pytest.raises(type(failure)):
            reranker.score("first", [hit("a", 1)])
        assert reranker.score("next valid query", [hit("a", 1)]) == [2.0]
    finally:
        reranker.close()


@pytest.mark.parametrize("scores", [None, [], [True], ["3"], [float("nan")], [float("inf")], [1, 2]])
def test_malformed_model_scores_recover_immediately(tmp_path, monkeypatch, scores):
    reranker = LocalReranker(tmp_path, "synthetic")
    outcomes = iter([scores, [-2.0]])
    monkeypatch.setattr(reranker, "_score", lambda *args: next(outcomes))
    try:
        with pytest.raises(RerankerMalformedOutput):
            reranker.score("query", [hit("a", 1)])
        assert reranker.score("valid", [hit("a", 1)]) == [-2.0]
    finally:
        reranker.close()


def test_timeout_busy_and_eventual_recovery_use_one_worker(tmp_path, monkeypatch):
    reranker = LocalReranker(tmp_path, "synthetic", timeout=.01)
    release = threading.Event()
    started = threading.Event()
    calls = []

    def score(*args):
        calls.append(True)
        started.set()
        release.wait(5)
        return [1.0]

    monkeypatch.setattr(reranker, "_score", score)
    try:
        with pytest.raises(TimeoutError):
            reranker.score("first", [hit("a", 1)])
        assert started.is_set()
        with pytest.raises(RerankerBusy):
            reranker.score("second", [hit("a", 1)])
        assert len(calls) == 1
        pending = reranker._pending
        release.set()
        assert pending.result(timeout=5) == [1.0]
        assert reranker.score("valid", [hit("a", 1)]) == [1.0]
    finally:
        release.set()
        reranker.close()


@pytest.mark.parametrize("failure,reason", [
    (RerankerInputError("PRIVATE"), "reranker_invalid_input"),
    (RerankerBusy("PRIVATE"), "reranker_busy"),
    (TimeoutError("PRIVATE"), "reranker_timeout"),
    (RerankerUnavailable("PRIVATE"), "reranker_unavailable"),
    (RerankerMalformedOutput("PRIVATE"), "reranker_malformed_scores"),
])
def test_hybrid_reason_codes_preserve_scope_and_recover(client, failure, reason, caplog):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    other = client.post("/api/workspaces", json={"name": "Other"}).json()["id"]
    upload(client, "ERR_AUTH_42 PRIVATE_OTHER", "other.txt", ws=other)
    retriever = service(client).retriever
    # This is the cutoff-policy recovery contract; the shipped windows policy fails closed instead.
    service(client).rag.support_policy = "cutoff"

    class Once:
        failed = False

        def score(self, query, hits):
            if not self.failed:
                self.failed = True
                raise failure
            return [3.0] * len(hits)

    retriever.reranker = Once()
    hits = retriever.retrieve("default", "ERR_AUTH_42", 5)
    assert hits and all("PRIVATE_OTHER" not in h.text for h in hits)
    assert retriever.diagnostics()["fallback"] == reason
    assert "PRIVATE" not in caplog.text
    assert retriever.retrieve("default", "ERR_AUTH_42", 5)
    assert retriever.diagnostics()["fallback"] is None
