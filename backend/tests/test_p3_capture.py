"""Synthetic real-pipeline capture must not load protected contracts or judge packages."""
import pytest

from tests.test_p3_retrieval import client, upload


@pytest.mark.parametrize("compare", [False, True])
def test_capture_uses_generated_inputs_and_keeps_extra_depth_separate(client, monkeypatch, compare):
    from evals import capture
    from evals import run_rag

    monkeypatch.setattr(capture, "load_contract", lambda *a, **k: pytest.fail("protected contract forbidden"))
    monkeypatch.setattr(run_rag, "load_dataset", lambda *a, **k: pytest.fail("protected dataset forbidden"))
    documents = [upload(client, "AVL deletion restores balance using single rotations.", "left.txt")]
    if compare:
        documents.append(upload(client, "AVL deletion restores balance using double rotations.", "right.txt"))
    question = "Compare left.txt and right.txt on AVL deletion" if compare else "Explain AVL deletion"

    class Resources:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.result = {"scope": "resource sampler stubbed in this no-extra-dependency correctness test"}

    def collect(c, case, workspace_id, model, ids, retries=0):
        response = c.post("/api/chat", json={"message": case["question"], "workspace_id": workspace_id, "use_documents": True})
        assert response.status_code == 200
        return {"id": case["id"], "status": "ok", "response": response.json()}

    monkeypatch.setattr(capture, "Resources", Resources)
    monkeypatch.setattr(capture, "collect_case", collect)
    report = {"workspace_id": "default", "model": "demo",
              "document_ids": {f"generated-{i}": doc["id"] for i, doc in enumerate(documents)}}
    result = capture.capture_one(client, client.app.state.services,
                                 {"id": "generated", "question": question}, report)
    trace = result["trace"]
    assert len(trace["delivered_hits"]) <= 5 and len(trace["usage_records"]) == 1
    assert len(trace["searches"]) == (2 if compare else 1)
    assert trace["evaluation_depth"]["requested_depth"] == 10
    assert trace["evaluation_depth"]["status"] == "available"
    assert len(trace["evaluation_depth"]["subqueries"]) == (2 if compare else 1)
    assert len(client.app.state.services.storage.list_usage()) == 1
    if compare:
        assert trace["ranked_hits"] == [] and "per-search" in trace["ranked_hits_status"]


@pytest.mark.parametrize("changed", ["cutoff", "fusion", "model", "prompts", "corpus", "labels", "environment"])
def test_resume_rejects_changed_effective_identity(changed):
    from evals.capture import require_resume_identity

    baseline = {key: "frozen" for key in ("cutoff", "fusion", "model", "prompts", "corpus", "labels", "environment")}
    require_resume_identity(baseline, dict(baseline))
    candidate = {**baseline, changed: "changed"}
    with pytest.raises(ValueError):
        require_resume_identity(baseline, candidate)
    with pytest.raises(ValueError):
        require_resume_identity(None, baseline)


def test_retrieval_identity_contains_actual_tokenizer_and_effective_cutoff(client):
    from evals.capture import retrieval_identity

    current = client.app.state.services.documents
    identity = retrieval_identity(current, current.rag)
    assert identity["tokenizer"] == current._tokenizer.identity
    assert identity["index_version"] == current.index_version
    assert identity["settings"]["rerank_min_score"] == current.rag.rerank_min_score


def test_real_asgi_capture_measures_rank_seven_without_changing_generation_five(client, monkeypatch):
    from app.rag.retriever import Hit
    from evals import capture

    current = client.app.state.services.documents
    documents = [upload(client, "Requested evidence at seven." if i == 7 else f"Unrelated entry {i}.", f"{i}.txt")
                 for i in range(1, 11)]
    ranked = []
    for i, doc in enumerate(documents, 1):
        position, = current.store.source_positions("default", doc["id"], current.embedder.name)
        row = current.store.get_chunks([position["id"]])[position["id"]]
        ranked.append(Hit(row["id"], doc["id"], doc["filename"], row["text"], row["location"], 11 - i))
    calls = []

    class Ranked:
        min_score = float("-inf")

        def retrieve(self, workspace, query, limit):
            calls.append(limit)
            return ranked[:limit]

        def diagnostics(self):
            return {}

    class Resources:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.result = {}

    def collect(c, case, workspace, model, ids, retries=0):
        response = c.post("/api/chat", json={"message": case["question"], "use_documents": True})
        assert response.status_code == 200
        return {"id": case["id"], "status": "ok", "response": response.json()}

    current.retriever = Ranked()
    monkeypatch.setattr(capture, "Resources", Resources)
    monkeypatch.setattr(capture, "collect_case", collect)
    result = capture.capture_one(client, client.app.state.services, {"id": "synthetic-rank-seven", "question": "Find requested evidence"},
                                 {"workspace_id": "default", "model": "demo",
                                  "document_ids": {str(i): doc["id"] for i, doc in enumerate(documents, 1)}})
    trace = result["trace"]
    assert len(trace["delivered_hits"]) == 5 and all(hit["source_id"] != "7" for hit in trace["delivered_hits"])
    extra = trace["evaluation_depth"]["subqueries"][0]["hits"]
    assert len(extra) == 10 and extra[6]["source_id"] == "7"
    assert calls == [5, 10] and len(current.storage.list_usage()) == 1
