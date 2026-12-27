"""Synthetic P3 tests. No dataset imports, private originals, model downloads or judge calls."""
import json
import sqlite3
import threading

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.rag.answer import NO_EVIDENCE_REPLY
from app.rag.config import RagSettings
from app.rag.hybrid import fuse
from app.rag.index import IndexManager
from app.rag.rerank import LocalReranker
from app.rag.retriever import Hit


class Scores:
    def score(self, query, hits):
        return [3.0 if "reset" in h.text else 1.0 for h in hits]


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, CHOTU_PROVIDER="demo", CHOTU_DB_PATH=tmp_path / "app.sqlite3",
                        NVIDIA_API_KEY="nvapi-DUMMY-TEST-KEY-0000000000", CHOTU_LANGSMITH_ENABLED=False)
    rag = RagSettings(_env_file=None, CHOTU_EMBEDDER="hash", CHOTU_CHUNKER="structured",
                      CHOTU_RETRIEVAL_STRATEGY="hybrid_rerank", CHOTU_CHUNK_TOKENS=64, CHOTU_OVERLAP_TOKENS=8)
    app = create_app(settings, callbacks=[], rag_settings=rag)
    app.state.services.documents.retriever.reranker = Scores()
    with TestClient(app, base_url="http://localhost") as c:
        yield c


def upload(client, text, name="manual.md", ws="default"):
    response = client.post("/api/documents", files={"file": (name, text.encode(), "text/plain")},
                           data={"workspace_id": ws})
    assert response.status_code == 201, response.text
    return response.json()


def service(client):
    return client.app.state.services.documents


def hit(cid, score, channel="dense"):
    return Hit(cid, "doc", "sample.txt", "source text", {"line_start": 1, "line_end": 1}, score,
               scores={("cosine" if channel == "dense" else "bm25"): score})


def test_P3_REQ08_rrf_is_hand_checked_deterministic_and_deduplicated():
    dense = [hit("a", 0.9), hit("b", 0.8), hit("a", 0.7)]
    lexical = [hit("b", 2, "lexical"), hit("c", 1, "lexical")]
    result = fuse(dense, lexical)
    assert [h.chunk_id for h in result] == ["b", "a", "c"]
    assert result[0].score == pytest.approx(1 / 62 + 1 / 61)
    assert result[0].scores["cosine"] == 0.8 and result[0].scores["bm25"] == 2
    assert fuse(dense, lexical) == result


def test_P3_REQ08_weighted_normalization_and_ties():
    a = fuse([hit("a", 0.8), hit("b", 0.4)], [hit("b", 200, "lexical"), hit("a", 100, "lexical")],
             "weighted", dense_weight=0.5)
    assert [h.chunk_id for h in a] == ["a", "b"]
    assert [h.score for h in a] == [0.5, 0.5]
    assert fuse([], []) == []
    assert fuse([hit("bad", float("nan"))], []) == []
    with pytest.raises(ValueError):
        fuse([], [], "bad")


def test_P3_REQ07_exact_identifiers_scoping_and_safe_query_syntax(client):
    upload(client, "# Network\nERR_AUTH_42 is reset using the local reset switch.")
    upload(client, "ERR_AUTH_99 does not refer to the same identifier.", name="different.txt")
    other = client.post("/api/workspaces", json={"name": "Other"}).json()["id"]
    upload(client, "# Private\nERR_AUTH_42 reveals SECRET_SENTINEL.", ws=other)
    s = service(client)
    hits = s.retriever.lexical.retrieve("default", '"ERR_AUTH_42" OR * NOT (', 5)
    assert hits and all("SECRET_SENTINEL" not in h.text for h in hits)
    assert all("ERR_AUTH_99" not in h.text for h in s.retriever.lexical.retrieve("default", "ERR_AUTH_42", 5))
    assert s.retriever.lexical.retrieve("default", "the and of", 5) == []
    assert s.retriever.lexical.retrieve("default", '"; DROP TABLE rag_chunks; --', 5) == []


def test_P3_REQ09_hybrid_rerank_citations_and_score_provenance(client):
    document = upload(client, "# Network\nERR_AUTH_42 is reset using the local reset switch.")
    response = client.post("/api/chat", json={"message": "How do I reset ERR_AUTH_42?", "use_documents": True})
    assert response.status_code == 200
    body = response.json()
    assert body["citations"] and "reset switch" in body["message"]["content"]
    detail = client.get("/api/citations/" + body["citations"][0]["id"]).json()
    assert detail["document_id"] == document["id"] and "ERR_AUTH_42" in detail["text"]
    diagnostic = service(client).retriever
    diagnostic.retrieve("default", "ERR_AUTH_42", 5)
    scores = diagnostic.diagnostics()["hits"][0]["scores"]
    assert {"cosine", "bm25", "rrf", "reranker_logit"} <= set(scores)
    assert "ERR_AUTH_42" not in json.dumps(diagnostic.diagnostics())


def test_P3_B03_records_cutoff_loss_and_request_summary(client):
    upload(client, "AVL trees maintain balance through rotations.", "notes.txt")
    service(client).rag.support_policy = "cutoff"
    retriever = service(client).retriever

    class Negative:
        def score(self, query, hits):
            return [-2.0] * len(hits)

    retriever.reranker = Negative()
    response = client.post("/api/chat", json={"message": "AVL trees", "use_documents": True})
    assert response.json()["citations"] == []
    retriever.retrieve("default", "AVL trees", 5)
    diagnostic = retriever.diagnostics()
    assert diagnostic["counts"]["reranked"] > 0
    assert diagnostic["counts"]["accepted"] == diagnostic["counts"]["delivered"] == 0
    assert {r["reason"] for r in diagnostic["rejected"]} == {"reranker_cutoff"}
    assert diagnostic["rejected"][0]["scores"]["reranker_logit"] == -2
    summary = client.app.state.chat_diagnostics[-1]["retrieval"]
    assert summary["counts"] == diagnostic["counts"]
    assert summary["losses"]["reranker_cutoff"] > 0
    assert "chunk_id" not in json.dumps(summary) and "AVL" not in json.dumps(summary)
    retriever.retrieve("default", "zebra xylophone", 5)
    assert retriever.diagnostics()["counts"]["reranked"] == 0


def test_P3_B03_separates_eligibility_budget_and_delivery(client, monkeypatch):
    retriever = service(client).retriever
    monkeypatch.setattr(retriever.dense, "retrieve", lambda *a: [
        hit("eligible-a", .9), hit("eligible-b", .8), hit("weak", .01)])
    monkeypatch.setattr(retriever.lexical, "retrieve", lambda *a: [])
    monkeypatch.setattr(retriever.dense.store, "get_chunks", lambda ids: {
        cid: {"workspace_id": "default", "index_version": retriever.dense.store.index_version,
              "embedder": retriever.dense.embedder.name} for cid in ids})
    retriever.settings = retriever.settings.model_copy(update={"candidate_k": 1})
    assert len(retriever.retrieve("default", "query", 0)) == 0
    diagnostic = retriever.diagnostics()
    assert diagnostic["counts"]["fused"] == 3
    assert {r["reason"] for r in diagnostic["rejected"]} == {
        "evidence_gate", "candidate_limit", "delivery_limit"}


@pytest.mark.parametrize("failure", [RuntimeError("PRIVATE_TEXT"), TimeoutError(), ValueError("bad model")])
def test_P3_REQ10_reranker_failure_reports_hybrid_fallback_without_text(client, caplog, failure):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    class Failed:
        def score(self, query, hits):
            raise failure
    retriever = service(client).retriever
    # Rollback policy: reranker failures fall back to hybrid results instead of failing closed.
    service(client).rag.support_policy = "cutoff"
    retriever.reranker = Failed()
    hits = retriever.retrieve("default", "ERR_AUTH_42", 5)
    assert hits and "reranker_logit" not in hits[0].scores
    assert retriever.diagnostics()["fallback"] in {"reranker_unavailable", "reranker_timeout"}
    counts = retriever.diagnostics()["counts"]
    assert counts["rerank_input"] > 0 and counts["reranked"] == 0
    assert counts["accepted"] == counts["delivered"] > 0
    assert "PRIVATE_TEXT" not in caplog.text and "using hybrid retrieval" in caplog.text


def test_P3_B03_records_source_validation_loss(client, monkeypatch):
    upload(client, "AVL trees maintain balance through rotations.", "notes.txt")
    service(client).rag.support_policy = "cutoff"
    retriever = service(client).retriever
    load = retriever.dense.store.get_chunks
    calls = 0

    def disappear(ids):
        nonlocal calls
        calls += 1
        return {} if calls == 3 else load(ids)

    monkeypatch.setattr(retriever.dense.store, "get_chunks", disappear)
    assert retriever.retrieve("default", "AVL trees", 5) == []
    diagnostic = retriever.diagnostics()
    assert diagnostic["counts"]["accepted"] > 0
    assert diagnostic["counts"]["source_valid"] == 0
    assert {r["reason"] for r in diagnostic["rejected"]} == {"source_invalid"}


def test_P3_REQ10_invalid_reranker_output_does_not_drop_hybrid_results(client):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    service(client).rag.support_policy = "cutoff"
    retriever = service(client).retriever
    class Invalid:
        def score(self, query, hits):
            return [float("nan")]
    retriever.reranker = Invalid()
    assert retriever.retrieve("default", "ERR_AUTH_42", 5)
    assert retriever.diagnostics()["fallback"] == "reranker_malformed_scores"


def test_P3_REQ15_unsupported_factual_request_refuses_but_overview_uses_openings(client):
    upload(client, "# Switch\nThe switch resets the local connection.")
    body = client.post("/api/chat", json={"message": "zebra xylophone quantum in my files", "use_documents": True}).json()
    assert body["message"]["content"] == NO_EVIDENCE_REPLY and body["citations"] == []
    body = client.post("/api/chat", json={"message": "Summarize this document", "use_documents": True}).json()
    assert body["citations"] and "switch" in body["message"]["content"]


@pytest.mark.parametrize("question", ["What is this file's quantum password?",
                                     "What is this document's secret code?",
                                     "What do these files say about xylophones?"])
def test_P3_REQ15_factual_file_questions_are_not_misclassified_as_overviews(client, question):
    assert service(client)._overview_request(question) is False


@pytest.mark.parametrize("question", ["What is this file about?", "What do you see in this file?",
                                     "What does this document contain?", "Give me an overview"])
def test_P3_REQ15_overview_questions_are_recognized(client, question):
    assert service(client)._overview_request(question) is True


def test_P3_REQ12_delete_reindex_and_restart_remove_stale_hits(client):
    document = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    s = service(client)
    assert s.retriever.retrieve("default", "ERR_AUTH_42", 5)
    s.reindex("default", document["id"])
    assert s.retriever.lexical.retrieve("default", "ERR_AUTH_42", 5)
    s.delete("default", document["id"])
    assert s.retriever.retrieve("default", "ERR_AUTH_42", 5) == []
    restarted = create_app(s.settings, callbacks=[], rag_settings=s.rag).state.services.documents
    try:
        assert restarted.retriever.retrieve("default", "ERR_AUTH_42", 5) == []
    finally:
        restarted.close()


def test_P3_REQ13_migration_preserves_citations_and_sessions(client):
    document = upload(client, "# Switch\nERR_AUTH_42 reset switch")
    result = client.post("/api/chat", json={"message": "reset ERR_AUTH_42", "use_documents": True}).json()
    citation_id = result["citations"][0]["id"]
    s = service(client)
    old_detail = s.citation(citation_id)
    changed = s.rag.model_copy(update={"chunk_tokens": 128})
    restarted = create_app(s.settings, callbacks=[], rag_settings=changed).state.services.documents
    try:
        with restarted._mutate:
            restarted._ensure_workspace("default")
        assert restarted.store.get_document(document["id"])["index_version"] == restarted.index_version
        assert restarted.citation(citation_id)["text"] == old_detail["text"]
        assert restarted.citation(citation_id)["location"] == old_detail["location"]
        assert restarted.storage.session_exists(result["session_id"])
        restarted.delete("default", document["id"])
        gone = restarted.citation(citation_id)
        assert gone["status"] == "source_deleted" and gone["text"] is None
    finally:
        restarted.close()


def test_P3_REQ13_interrupted_migration_leaves_previous_generation_usable(client, monkeypatch):
    document = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    s = service(client)
    before = s.store.generation("default")
    restarted = create_app(s.settings, callbacks=[], rag_settings=s.rag.model_copy(
        update={"chunk_tokens": 128})).state.services.documents
    def failed(*args):
        raise RuntimeError("synthetic embedding failure")
    monkeypatch.setattr(restarted.embedder, "embed_documents", failed)
    try:
        with pytest.raises(RuntimeError):
            restarted._ensure_workspace("default")
        assert s.store.generation("default") == before
        assert s.store.get_document(document["id"])["index_version"] == s.index_version
        assert s.retriever.lexical.retrieve("default", "ERR_AUTH_42", 5)
    finally:
        restarted.close()


def test_P3_REQ13_faiss_failed_rebuild_cannot_serve_stale_generation(client, monkeypatch):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    s = service(client)
    old_generation = s.store.generation("default")
    monkeypatch.setattr(s.indexes, "rebuild", lambda *args: (_ for _ in ()).throw(RuntimeError()))
    upload(client, "ERR_NEW_99 replacement connection", "new.txt")
    assert s.store.generation("default") != old_generation
    assert s.indexes.search("default", s.embedder.embed_query("ERR_NEW_99"), 5,
                            s.store.generation("default")) is None
    assert s.store.lexical_search("default", "ERR_NEW_99", 5, s.embedder.name)


def test_P3_REQ13_faiss_detects_torn_index_metadata_pair(tmp_path):
    manager = IndexManager(tmp_path, 2, "synthetic")
    manager.rebuild("default", ["a"], np.array([[1, 0]], dtype=np.float32), "a")
    previous_metadata = (tmp_path / "default" / "ids.json").read_bytes()
    manager.rebuild("default", ["b"], np.array([[0, 1]], dtype=np.float32), "b")
    (tmp_path / "default" / "ids.json").write_bytes(previous_metadata)
    assert IndexManager(tmp_path, 2, "synthetic").search("default", np.array([1, 0]), 1, "a") is None


def test_P3_REQ13_wrong_vector_dimension_is_reindexed(client):
    document = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    s = service(client)
    with sqlite3.connect(s.store.path) as c:
        c.execute("UPDATE rag_chunks SET vector=?", (b"broken",))
    s._ensure_workspace("default")
    assert s.store.vectors_compatible("default", s.embedder.dim)
    assert s.store.get_document(document["id"])["chunk_count"]


def test_P3_REQ10_rerank_timeout_has_bounded_queue(tmp_path, monkeypatch):
    reranker = LocalReranker(tmp_path, "synthetic", timeout=0.01)
    release = threading.Event()
    started = threading.Event()
    def slow(*args):
        started.set()
        release.wait(3)
        return [1.0]
    monkeypatch.setattr(reranker, "_score", slow)
    try:
        with pytest.raises(TimeoutError):
            reranker.score("query", [hit("a", 1)])
        assert started.is_set()
        with pytest.raises(RuntimeError):
            reranker.score("query", [hit("a", 1)])
    finally:
        release.set()
        reranker.close()


def test_P3_REQ12_consent_is_checked_before_retrieval(client, monkeypatch):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    s = service(client)
    s.settings.provider = "nim"
    s.set_consent("default", False)
    def forbidden(*args):
        pytest.fail("retrieval ran before consent")
    monkeypatch.setattr(s.retriever, "retrieve", forbidden)
    response = client.post("/api/chat", json={"message": "ERR_AUTH_42", "use_documents": True})
    assert response.status_code == 409


def test_P3_REQ15_streaming_keeps_citations(client):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    response = client.post("/api/chat", json={"message": "reset ERR_AUTH_42", "use_documents": True},
                           headers={"Accept": "text/event-stream"})
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/event-stream")
    assert '"done"' in response.text and '"citations": [' in response.text


def test_P3_REQ01_sample_tools_still_work_in_document_mode(client):
    upload(client, "Switch resets the local connection", "manual.txt")
    result = client.post("/api/chat", json={"message": "What is the status of atlas?", "use_documents": True}).json()
    assert result["tool_activity"][0]["name"] == "get_project_status"
    assert result["citations"] == []
    assert client.app.state.chat_diagnostics[-1]["retrieval"] is None


@pytest.mark.parametrize("stream", [False, True])
def test_p3_c01_route_after_refusal(client, stream):
    from tests.test_streaming import SSE, events

    upload(client, "AVL trees maintain balance through rotations. Atlas status is pending.")
    sid = None

    def ask(message, route):
        nonlocal sid
        response = client.post("/api/chat", headers=SSE if stream else {}, json={
            "message": message, "session_id": sid, "use_documents": True})
        body = events(response)[-1]["response"] if stream else response.json()
        sid = body["session_id"]
        record = client.app.state.chat_diagnostics[-1]
        assert record["route"] == route
        assert (record["retrieval"] is not None) == (route == "documents")
        assert record["request_id"] == body["request_id"]
        return body

    assert ask("zebra xylophone quantum in my files", "documents")["message"]["content"] == NO_EVIDENCE_REPLY
    for message in ("Hi!", "thank you"):
        reply = ask(message, "social")
        assert reply["message"]["content"] != NO_EVIDENCE_REPLY
        assert not reply["citations"] and not reply["tool_activity"]
        assert client.app.state.chat_diagnostics[-1]["provider_calls"] == 0
    assert not ask("What is 23 + 17?", "general")["citations"]
    assert ask("What is the status of Atlas?", "sample_tool")["tool_activity"]
    assert ask("Search sample notes for Atlas", "sample_tool")["tool_activity"][0]["name"] == "search_sample_notes"
    assert ask("Hi, explain AVL from my PDF", "documents")["citations"]
    assert ask("What is the status of Atlas in my notes?", "documents")["citations"]
    ask("What about deletion?", "documents")


def test_p3_c01_local_greeting_without_sharing(client, monkeypatch):
    docs = service(client)
    docs.settings.provider = "nim"
    docs.set_consent("default", False)
    monkeypatch.setattr(docs.retriever, "retrieve", lambda *args: pytest.fail("unexpected search"))
    monkeypatch.setattr(docs.chat_service, "model_factory", lambda *args: pytest.fail("unexpected provider"))
    for message, status in [("hello", 200), ("hi, explain this file", 409)]:
        response = client.post("/api/chat", json={"message": message, "use_documents": True})
        assert response.status_code == status
    assert client.app.state.chat_diagnostics[0]["source"] == "local_reply"


@pytest.mark.parametrize("stream", [False, True])
def test_p3_c02_local_inventory(client, monkeypatch, stream):
    from tests.test_p3_conversation import revision_notes
    from tests.test_streaming import SSE, events

    docs = service(client)
    docs.settings.provider = "nim"
    docs.set_consent("default", False)
    monkeypatch.setattr(docs.retriever, "retrieve", lambda *a: pytest.fail("unexpected retrieval"))
    monkeypatch.setattr(docs.chat_service, "model_factory", lambda *a: pytest.fail("unexpected provider"))
    sid = docs.storage.create_session()["id"]

    def ask(message):
        response = client.post("/api/chat", headers=SSE if stream else {}, json={
            "message": message, "use_documents": True, "session_id": sid})
        assert response.status_code == 200
        body = events(response)[-1]["response"] if stream else response.json()
        assert not body["citations"] and not body["tool_activity"]
        record = client.app.state.chat_diagnostics[-1]
        assert record["route"] == "inventory" and record["provider_calls"] == 0
        assert "notes.pdf" not in str(record)
        return body["message"]["content"]

    assert "No files" in ask("is there any doc in memory")
    other = docs.create_workspace("Other")["id"]
    docs.upload(other, "hidden.txt", b"hidden")
    pdf = docs.upload("default", "notes.pdf", revision_notes())
    docs.upload("default", "outline.md", b"# private passage")
    for message in ("Which files are attached?", "How many pages does my PDF have?", "Is indexing finished?"):
        reply = ask(message)
        assert "notes.pdf" in reply and "40 pages" in reply and "indexed" in reply
        assert "outline.md" in reply and "hidden" not in reply and "private passage" not in reply
        assert "coverage" in reply
    assert docs.storage.recent_messages(sid, 20) == []
    assert "notes.pdf" in client.get(f"/api/sessions/{sid}").text
    docs.delete("default", pdf["id"])
    assert "notes.pdf" not in ask("What files did I upload?")
    assert client.post("/api/chat", json={"message": "How many pages discuss AVL?", "use_documents": True}).status_code == 409


def test_p3_c02_reject_missing_and_mismatched_chat_scope(client):
    docs = service(client)
    owner = docs.storage.create_session()["id"]
    other = docs.storage.create_session()["id"]
    ws = docs.create_workspace("chat:" + owner)["id"]
    docs.upload(ws, "secret.txt", b"hidden")
    for workspace, sid in [(ws, other), (ws, None), ("f" * 32, owner), (ws, "f" * 32)]:
        response = client.post("/api/chat", json={"message": "List my files", "session_id": sid,
                                                   "use_documents": True, "workspace_id": workspace})
        assert response.status_code == 404 and "secret" not in response.text


def test_p3_c02_inventory_history_survives_upgrade_without_model_disclosure(tmp_path):
    from app.storage.db import Storage

    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.execute("""CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT,
                        content TEXT, tool_activity TEXT, request_id TEXT, created_at TEXT)""")
        conn.execute("INSERT INTO messages VALUES (1, 'old', 'user', 'prior', '[]', 'r1', '')")
    storage = Storage(path)
    assert storage.recent_messages("old", 2)[0]["content"] == "prior"
    sid = storage.save_exchange(None, "hello", "hi", [], "r2")
    storage.save_exchange(sid, "List files", "private.pdf", [], "r3", local_only=True)
    reopened = Storage(path)
    assert [m["content"] for m in reopened.recent_messages(sid, 2)] == ["hello", "hi"]
    assert reopened.get_session(sid)["messages"][-1]["content"] == "private.pdf"


def test_p3_c03_followup_search_keeps_original_and_switches_topic(client, monkeypatch):
    upload(client, "AVL trees use rotations. AVL deletion and insertion restore balance.")
    upload(client, "B trees support deletion and insertion.", "other.txt")
    docs = service(client)
    search = docs.retriever.retrieve
    queries = []

    def capture(ws, query, k):
        queries.append(query)
        return search(ws, query, k)

    monkeypatch.setattr(docs.retriever, "retrieve", capture)
    sid = docs.storage.create_session()["id"]

    def ask(message):
        body = client.post("/api/chat", json={"message": message, "session_id": sid, "use_documents": True}).json()
        assert body["citations"]
        assert docs.storage.get_session(sid)["messages"][-2]["content"] == message

    ask("Explain AVL trees")
    ask("What about deletion?")
    assert queries[-1] == "AVL trees deletion"
    ask("And insertion?")
    assert queries[-1] == "AVL trees insertion"
    ask("Explain B trees")
    assert queries[-1] == "Explain B trees"
    ask("What about deletion?")
    assert queries[-1] == "B trees deletion"
    docs.settings.history_message_limit = 2
    reply = client.post("/api/chat", json={"message": "Explain it", "session_id": sid, "use_documents": True})
    assert not reply.json()["citations"] and len(queries) == 5


@pytest.mark.parametrize("case", ["deleted", "stale", "workspace", "refused", "ambiguous", "new_chat"])
def test_p3_c03_unresolved_followup_clarifies_locally(client, monkeypatch, case):
    doc = upload(client, "AVL trees and red-black trees use rotations.")
    docs = service(client)
    topic = "Compare AVL trees and red-black trees" if case == "ambiguous" else "Explain AVL trees"
    first = client.post("/api/chat", json={"message": topic, "use_documents": True}).json()
    assert first["citations"]
    sid, ws = first["session_id"], "default"
    if case == "deleted":
        docs.delete(ws, doc["id"])
    elif case == "stale":
        with sqlite3.connect(docs.store.path) as conn:
            conn.execute("UPDATE rag_citations SET chunk_id='obsolete'")
    elif case == "workspace":
        ws = docs.create_workspace("Other")["id"]
    elif case == "refused":
        docs.storage.save_exchange(sid, "Explain graphs", NO_EVIDENCE_REPLY, [], "miss")
    elif case == "new_chat":
        sid = docs.storage.create_session()["id"]
    monkeypatch.setattr(docs.retriever, "retrieve", lambda *a: pytest.fail("ambiguous search"))
    result = client.post("/api/chat", json={"message": "What about deletion?", "session_id": sid,
                                           "use_documents": True, "workspace_id": ws}).json()
    assert "Which topic" in result["message"]["content"] and result["citations"] == []
    record = client.app.state.chat_diagnostics[-1]
    assert record["route"] == "clarify" and record["provider_calls"] == 0


def test_p3_c04_interleaved_json_and_streaming_parity(client, monkeypatch):
    from app.models.fakes import ScriptedChatModel
    from tests.helpers import ScriptedFactory, text
    from tests.test_streaming import SSE, events

    docs = service(client)
    docs.settings.provider = "nim"
    scopes = {}
    for topic in ("AVL trees", "Hash tables"):
        ws = docs.create_workspace(topic)["id"]
        docs.set_consent(ws, True)
        doc = upload(client, f"{topic} support deletion and insertion.", f"{topic}.txt", ws)
        scopes[topic] = (ws, doc["id"])

    prompts, searches = [], []
    generate = ScriptedChatModel._generate
    retrieve = docs.retriever.retrieve

    def capture_prompt(model, messages, **kwargs):
        prompts.append([m.content for m in messages])
        return generate(model, messages, **kwargs)

    def capture_search(ws, query, k):
        searches.append((ws, query))
        return retrieve(ws, query, k)

    monkeypatch.setattr(ScriptedChatModel, "_generate", capture_prompt)
    monkeypatch.setattr(docs.retriever, "retrieve", capture_search)
    a, b = scopes
    turns = [
        (a, "zebra xylophone quantum in my files", "documents", "fixed_refusal", "zebra xylophone quantum in my files"),
        (a, "Hi!", "social", "local_reply", None),
        (a, "is there any doc in memory", "inventory", "local_reply", None),
        (a, "Explain AVL trees", "documents", "provider", "Explain AVL trees"),
        (b, "What about deletion?", "clarify", "local_reply", None),
        (b, "Explain Hash tables", "documents", "provider", "Explain Hash tables"),
        (a, "What about deletion?", "documents", "provider", "AVL trees deletion"),
        (b, "What about deletion?", "documents", "provider", "Hash tables deletion"),
    ]

    def replay(stream):
        sessions = {topic: docs.storage.create_session()["id"] for topic in scopes}
        factory = ScriptedFactory(*[[text(f"{topic} [1]")] for topic, _, _, source, _ in turns
                                    if source == "provider"])
        monkeypatch.setattr(docs.chat_service, "model_factory", factory)
        results = []
        for topic, message, route, source, query in turns:
            ws, doc_id = scopes[topic]
            start, before = len(searches), len(prompts)
            response = client.post("/api/chat", headers=SSE if stream else {}, json={
                "message": message, "session_id": sessions[topic], "use_documents": True, "workspace_id": ws})
            assert response.status_code == 200
            if stream:
                sequence = events(response)
                assert [e["type"] for e in sequence if e["type"] in {"done", "error"}] == ["done"]
                body = sequence[-1]["response"]
            else:
                body = response.json()
            record = client.app.state.chat_diagnostics[-1]
            assert body["session_id"] == sessions[topic]
            assert record["request_id"] == body["request_id"] == response.headers["x-request-id"]
            assert (record["route"], record["source"]) == (route, source)
            assert searches[start:] == ([(ws, query)] if query else [])
            assert record["provider_calls"] == len(prompts) - before == int(source == "provider")
            assert [c["document_id"] for c in body["citations"]] == ([doc_id] if source == "provider" else [])
            other = b if topic == a else a
            assert other not in body["message"]["content"]
            if source == "provider":
                assert other not in str(prompts[-1])
                assert prompts[-1][-1].endswith("Question: " + message)
                assert "Local files:" not in str(prompts[-1])
            results.append((body["message"], [(c["filename"], c["location"]) for c in body["citations"]],
                            record["retrieval"] and record["retrieval"]["followup"]))
        assert factory.built == 4
        for topic, sid in sessions.items():
            saved = client.get(f"/api/sessions/{sid}").json()["messages"]
            assert [m["content"] for m in saved if m["role"] == "user"] == [
                message for target, message, *_ in turns if target == topic]
        return results

    assert replay(False) == replay(True)


@pytest.mark.parametrize("stream", [False, True])
def test_p3_c04_mismatched_chat_cannot_retrieve_another_chats_files(client, stream):
    from tests.test_streaming import SSE

    docs = service(client)
    owner = docs.storage.create_session()["id"]
    other = docs.storage.create_session()["id"]
    ws = docs.create_workspace("chat:" + owner)["id"]
    upload(client, "AVL trees contain PRIVATE_SENTINEL.", ws=ws)
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "session_id": other, "workspace_id": ws, "message": "Explain AVL trees", "use_documents": True})
    assert response.status_code == 404 and "PRIVATE_SENTINEL" not in response.text
    assert client.app.state.chat_diagnostics[-1]["retrieval"] is None
    assert docs.storage.get_session(other)["messages"] == []
    valid = client.post("/api/chat", json={"session_id": owner, "workspace_id": ws,
                                           "message": "Explain AVL trees", "use_documents": True})
    assert valid.status_code == 200 and valid.json()["citations"]


def test_P3_REQ13_missing_lexical_cache_is_rebuilt_from_sqlite(client):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    s = service(client)
    with sqlite3.connect(s.store.path) as c:
        c.execute("DROP TABLE rag_lexical")
    assert s.retriever.lexical.retrieve("default", "ERR_AUTH_42", 5)


def test_P3_REQ12_fts_and_chunks_roll_back_together_on_failed_replace(client):
    document = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    s = service(client)
    with pytest.raises(sqlite3.IntegrityError):
        s.store.replace_chunks(document["id"], [
            {"id": "broken", "document_id": "missing-document", "workspace_id": "default", "ordinal": 0,
             "text": "ERR_NEW_99", "location": {}, "start_offset": 0, "end_offset": 10,
             "vector": np.zeros(s.embedder.dim)}], page_count=None, embedder=s.embedder.name)
    assert s.retriever.lexical.retrieve("default", "ERR_AUTH_42", 5)
    assert s.retriever.lexical.retrieve("default", "ERR_NEW_99", 5) == []


def test_P3_REQ12_foreign_workspace_ids_in_a_poisoned_dense_cache_are_rejected(client):
    upload(client, "ERR_AUTH_42 local reset switch", "local.txt")
    other = client.post("/api/workspaces", json={"name": "Other"}).json()["id"]
    upload(client, "FOREIGN_SENTINEL is never shared", "foreign.txt", ws=other)
    s = service(client)
    ids, vectors = s.store.workspace_vectors(other, s.embedder.name, s.embedder.dim)
    s.indexes.rebuild("default", ids, vectors, s.store.generation("default"))
    assert s.retriever.dense.retrieve("default", "FOREIGN_SENTINEL", 5) == []
    assert all("FOREIGN_SENTINEL" not in h.text
               for h in s.retriever.retrieve("default", "FOREIGN_SENTINEL", 5))


def test_P3_REQ12_deleted_during_rerank_is_not_returned(client):
    document = upload(client, "ERR_AUTH_42 local reset switch", "local.txt")
    s = service(client)
    class DeleteDuringRank:
        deleted = False

        def score(self, query, hits):
            if not self.deleted:
                self.deleted = True
                s.delete("default", document["id"])
            return [2.0 for _ in hits]
    s.retriever.reranker = DeleteDuringRank()
    assert s.retriever.retrieve("default", "ERR_AUTH_42", 5) == []
