"""Internal local search contract; no answer model, keys or private inputs."""
import pytest

from app.rag.errors import DocumentError
from app.rag.retriever import SearchRequest
from tests.test_p3_retrieval import client, service, upload


@pytest.mark.parametrize("query,limit", [("", 5), (" " * 2, 5), ("x" * 8001, 5), ("x", 0),
                                         ("x", 101), ("x", True), ("x", 2.5)])
def test_search_request_rejects_invalid_budget(query, limit):
    with pytest.raises(ValueError):
        SearchRequest("default", query, limit)


def test_search_request_rejects_mutable_document_scope():
    with pytest.raises(ValueError):
        SearchRequest("default", "query", document_ids={"document"})


@pytest.mark.parametrize("channel", ["dense", "lexical", "hybrid"])
def test_document_restriction_precedes_candidate_limit(client, channel):
    current = service(client)
    selected = upload(client, "AVL deletion restores ancestor balance using rotations.", "selected.txt")
    for number in range(8):
        upload(client, f"AVL AVL AVL deletion deletion deletion unrelated detail {number}", f"other{number}.txt")
    scope = frozenset({selected["id"]})
    retriever = {"dense": current.retriever.dense, "lexical": current.retriever.lexical,
                 "hybrid": current.retriever}[channel]
    hits = retriever.retrieve("default", "AVL deletion", 1, document_ids=scope)
    assert hits and {hit.document_id for hit in hits} == scope


def test_search_is_local_and_rejects_disallowed_documents_before_embedding(client, monkeypatch):
    current = service(client)
    doc = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    other = current.create_workspace("Other")["id"]
    private = upload(client, "ERR_AUTH_42 PRIVATE", "other.txt", ws=other)
    current.settings.provider = "nim"
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: pytest.fail("generation is forbidden"))
    evidence = current.search(SearchRequest("default", "ERR_AUTH_42", document_ids=frozenset({doc["id"]})))
    assert evidence.generation == current.store.generation("default")
    assert evidence.hits and evidence.workspace_id == "default"
    assert all("PRIVATE" not in hit.text for hit in evidence.hits)
    monkeypatch.setattr(current.embedder, "embed_query", lambda *a: pytest.fail("invalid scope must not embed"))
    for document_id in (private["id"], "0" * 32):
        with pytest.raises(DocumentError) as caught:
            current.search(SearchRequest("default", "ERR_AUTH_42", document_ids=frozenset({document_id})))
        assert caught.value.status_code == 404


def test_empty_scope_never_becomes_all_documents(client, monkeypatch):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    monkeypatch.setattr(current.embedder, "embed_query", lambda *a: pytest.fail("empty scope must not embed"))
    assert current.search(SearchRequest("default", "ERR_AUTH_42", document_ids=frozenset())).hits == ()


@pytest.mark.parametrize("query", ["C", "Go", "io", "ERR_AUTH_42", "v1.2"])
def test_short_technical_terms_survive_lexical_search(client, query):
    current = service(client)
    doc = upload(client, f"Technical identifier {query} documented here.", "manual.txt")
    hits = current.retriever.lexical.retrieve("default", query, 5, document_ids=frozenset({doc["id"]}))
    assert hits and all(hit.document_id == doc["id"] for hit in hits)


def test_search_detects_generation_change(client, monkeypatch):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    retrieve = current.retriever.retrieve

    def changed(*args, **kwargs):
        hits = retrieve(*args, **kwargs)
        current.upload("default", "new.txt", b"Another generation")
        return hits

    monkeypatch.setattr(current.retriever, "retrieve", changed)
    with pytest.raises(DocumentError) as caught:
        current.search(SearchRequest("default", "ERR_AUTH_42"))
    assert caught.value.code == "source_changed"


@pytest.mark.parametrize("bad", [[1], None, "not-a-vector", [float("nan")] * 384, [float("inf")] * 384])
def test_invalid_query_vectors_fail_safely_without_poisoning_next_query(client, monkeypatch, bad):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    embed = current.embedder.embed_query
    monkeypatch.setattr(current.embedder, "embed_query", lambda *a: bad)
    with pytest.raises(DocumentError) as caught:
        current.search(SearchRequest("default", "ERR_AUTH_42"))
    assert caught.value.code == "embedding_unavailable"
    monkeypatch.setattr(current.embedder, "embed_query", embed)
    assert current.search(SearchRequest("default", "ERR_AUTH_42")).hits
