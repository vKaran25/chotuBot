"""Rank ordering and depth-qualified evidence capture without benchmark imports."""
import pytest

from app.rag.retriever import Hit
from evals.retrieval_depth import collect_extra_depth, stage_at_depth
from tests.test_p3_retrieval import client, service, upload


def test_rank_seven_can_be_measured_without_changing_delivered_five():
    ranked = [Hit(str(i), "relevant" if i == 7 else "other", "generated.txt", "source", {}, 10 - i)
              for i in range(1, 11)]
    calls = []

    def retrieve(ws, query, limit):
        calls.append(limit)
        return ranked[:limit]

    delivered = retrieve("default", "generated query", 5)
    extra = collect_extra_depth(retrieve, ("default", "generated query", 5), {})
    assert len(delivered) == 5 and all(hit.document_id != "relevant" for hit in delivered)
    assert extra[6].document_id == "relevant" and calls == [5, 10]
    assert delivered == ranked[:5]
    assert stage_at_depth({"candidate_stages": {"dense": {"requested_depth": 5, "hits": []}}}, "dense", 10)["status"] == "unavailable"
    assert stage_at_depth({}, "dense", 10)["status"] == "unavailable"


def test_hybrid_keeps_negative_rank_order_before_acceptance_cutoff(client):
    upload(client, "AVL deletion uses rotations", "avl.txt")
    current = service(client)

    class Negative:
        def score(self, query, hits):
            return [-2.0] * len(hits)

    current.retriever.reranker = Negative()
    assert current.retriever.retrieve("default", "AVL deletion", 5) == []
    diagnostic = current.retriever.diagnostics()
    ranked = stage_at_depth(diagnostic, "reranked_before_cutoff", 10)
    assert ranked["status"] == "available" and ranked["hits"]
    assert ranked["hits"][0]["scores"]["reranker_logit"] == -2
    assert diagnostic["candidate_stages"]["accepted"]["hits"] == []
    assert diagnostic["candidate_stages"]["delivered"]["hits"] == []
    assert "AVL" not in str(diagnostic)


def test_lexical_candidate_can_rank_and_then_fail_support_policy(client):
    upload(client, "The connection uses a local reset switch.", "manual.txt")
    current = service(client)

    class Irrelevant:
        def score(self, query, hits):
            return [-9.0] * len(hits)

    current.retriever.reranker = Irrelevant()
    assert current.retriever.retrieve("default", "connection quantum", 5) == []
    stages = current.retriever.diagnostics()["candidate_stages"]
    assert stages["lexical"]["hits"] and stages["eligible"]["hits"]
    assert stages["reranked_before_cutoff"]["hits"] and not stages["accepted"]["hits"]


def test_capture_distinguishes_short_exhausted_list_from_shallow_historical_capture():
    captured = {"candidate_stages": {"dense": {"requested_depth": 20, "hits": [{"chunk_id": "only"}]}}}
    assert stage_at_depth(captured, "dense", 10)["hits"] == [{"chunk_id": "only"}]
    with pytest.raises(ValueError):
        stage_at_depth(captured, "dense", 0)
