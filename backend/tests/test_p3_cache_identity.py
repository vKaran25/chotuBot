"""Tokenizer/cache identity and recovery on disposable synthetic workspaces."""
import json

import numpy as np
import pytest

from app.main import create_app
from app.rag.errors import DocumentError
from app.rag.index import IndexManager
from app.rag.structured import WordTokenizer
from tests.test_p3_retrieval import client, service, upload


def test_actual_tokenizer_identity_changes_generation_and_preserves_citations(client, monkeypatch):
    current = service(client)
    doc = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    answer = client.post("/api/chat", json={"message": "ERR_AUTH_42 reset", "use_documents": True}).json()
    citation = answer["citations"][0]["id"]
    old_quote = current.citation(citation)["text"]
    old_ids, _ = current.store.workspace_vectors("default", current.embedder.name, current.embedder.dim)
    restarted = create_app(current.settings, callbacks=[], rag_settings=current.rag).state.services.documents
    try:
        calls = []
        tokenizer = WordTokenizer()
        tokenizer.identity = "synthetic-changed-tokenizer"

        def load():
            calls.append(True)
            return tokenizer

        monkeypatch.setattr(restarted.embedder, "tokenizer", load)
        assert "validation pending" in restarted._inventory("default")
        assert calls == []  # local metadata must not load models
        restarted._ensure_workspace("default")
        assert len(calls) == 1
        assert restarted.index_version != current.index_version
        assert restarted.store.get_document(doc["id"])["index_version"] == restarted.index_version
        new_ids, _ = restarted.store.workspace_vectors("default", restarted.embedder.name, restarted.embedder.dim)
        assert new_ids and set(old_ids).isdisjoint(new_ids)
        assert restarted.citation(citation)["text"] == old_quote
        restarted._ensure_workspace("default")
        assert len(calls) == 1
    finally:
        restarted.close()


@pytest.mark.parametrize("damage", [
    "reverse_ids", "duplicate_ids", "non_string_ids", "missing_ids_checksum", "missing_vector_checksum",
    "vector_bytes", "missing_index", "missing_metadata",
])
def test_cache_damage_is_rejected_before_search(tmp_path, damage):
    manager = IndexManager(tmp_path, 2, "synthetic")
    manager.rebuild("default", ["a", "b"], np.eye(2, dtype=np.float32), "generation")
    metadata_path = tmp_path / "default/ids.json"
    index_path = tmp_path / "default/index.faiss"
    metadata = json.loads(metadata_path.read_text())
    if damage == "reverse_ids":
        metadata["ids"].reverse()
    elif damage == "duplicate_ids":
        metadata["ids"] = ["a", "a"]
    elif damage == "non_string_ids":
        metadata["ids"] = [1, 2]
    elif damage == "missing_ids_checksum":
        del metadata["ids_checksum"]
    elif damage == "missing_vector_checksum":
        del metadata["checksum"]
    elif damage == "vector_bytes":
        index_path.write_bytes(b"broken")
    elif damage == "missing_index":
        index_path.unlink()
    elif damage == "missing_metadata":
        metadata_path.unlink()
    if damage != "missing_metadata":
        metadata_path.write_text(json.dumps(metadata))
    assert IndexManager(tmp_path, 2, "synthetic").search("default", np.array([1, 0]), 2, "generation") is None


def test_version_change_discards_memory_cache(tmp_path):
    manager = IndexManager(tmp_path, 2, "synthetic", "first")
    manager.rebuild("default", ["a"], np.array([[1, 0]], dtype=np.float32), "generation")
    assert manager.search("default", np.array([1, 0]), 1, "generation") == [("a", 1.0)]
    manager.set_version("second")
    assert manager.search("default", np.array([1, 0]), 1, "generation") is None


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_sqlite_vectors_are_reindexed(client, value):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    vector = np.zeros(current.embedder.dim, dtype=np.float32)
    vector[0] = value
    with current.store._conn() as conn:
        conn.execute("UPDATE rag_chunks SET vector=?", (vector.tobytes(),))
    assert not current.store.vectors_compatible("default", current.embedder.dim)
    current._ensure_workspace("default")
    assert current.store.vectors_compatible("default", current.embedder.dim)
    assert current.retriever.retrieve("default", "ERR_AUTH_42", 5)


def test_cache_recovery_uses_sqlite_without_originals(client):
    current = service(client)
    doc = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    current._path("default", doc["id"], "txt").unlink()
    (current.root / "indexes/default/index.faiss").write_bytes(b"broken cache")
    restarted = create_app(current.settings, callbacks=[], rag_settings=current.rag).state.services.documents
    try:
        restarted._ensure_workspace("default")
        hits = restarted.retriever.dense.retrieve("default", "ERR_AUTH_42", 5)
        assert hits and hits[0].document_id == doc["id"]
    finally:
        restarted.close()


def test_missing_original_blocks_migration_without_destroying_prior_state(client):
    current = service(client)
    doc = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    before = current.store.generation("default")
    current._path("default", doc["id"], "txt").unlink()
    restarted = create_app(current.settings, callbacks=[], rag_settings=current.rag.model_copy(
        update={"chunk_tokens": 128})).state.services.documents
    try:
        with pytest.raises(DocumentError) as caught:
            restarted._ensure_workspace("default")
        assert caught.value.code == "source_file_missing"
        assert current.store.generation("default") == before
        assert current.retriever.retrieve("default", "ERR_AUTH_42", 5)
    finally:
        restarted.close()


def test_mid_commit_migration_failure_rolls_back_every_document(client, monkeypatch):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    upload(client, "ERR_NEW_99 network restart", "other.txt")
    before = current.store.generation("default")
    old_ids, old_vectors = current.store.workspace_vectors("default", current.embedder.name, current.embedder.dim)
    changed = current.rag.model_copy(update={"chunk_tokens": 128})
    restarted = create_app(current.settings, callbacks=[], rag_settings=changed).state.services.documents
    chunk_rows = restarted.store._chunk_rows
    calls = 0

    def fail_second(*args):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("injected mid-transaction failure")
        return chunk_rows(*args)

    monkeypatch.setattr(restarted.store, "_chunk_rows", fail_second)
    try:
        with pytest.raises(OSError):
            restarted._ensure_workspace("default")
        assert calls == 2 and current.store.generation("default") == before
        ids, vectors = current.store.workspace_vectors("default", current.embedder.name, current.embedder.dim)
        assert ids == old_ids and np.array_equal(vectors, old_vectors)
    finally:
        restarted.close()
    recovered = create_app(current.settings, callbacks=[], rag_settings=current.rag).state.services.documents
    try:
        recovered._ensure_workspace("default")
        assert recovered.store.generation("default") == before
        assert recovered.retriever.lexical.retrieve("default", "ERR_AUTH_42", 5)
    finally:
        recovered.close()
