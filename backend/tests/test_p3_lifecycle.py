"""Explicit ownership, transaction boundaries and durable cleanup on synthetic state."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import threading

import pytest

from app.main import create_app
from tests.test_p3_retrieval import client, service, upload


def owned(client):
    sid = client.post("/api/sessions", json={}).json()["id"]
    response = client.post("/api/workspaces", json={"name": "Owned", "owner_session_id": sid})
    assert response.status_code == 201
    return sid, response.json()["id"]


def test_explicit_ownership_is_durable_and_not_name_based(client):
    sid, ws = owned(client)
    current = service(client)
    assert current.workspace(ws)["owner_session_id"] == sid
    restarted = create_app(current.settings, callbacks=[], rag_settings=current.rag).state.services.documents
    try:
        assert restarted.workspace(ws)["owner_session_id"] == sid
    finally:
        restarted.close()
    other = client.post("/api/sessions", json={}).json()["id"]
    response = client.post("/api/chat", json={"message": "list files", "session_id": other,
                                            "use_documents": True, "workspace_id": ws})
    assert response.status_code == 404


def test_unknown_owner_is_rejected_without_creating_workspace(client):
    before = client.get("/api/workspaces").json()["workspaces"]
    assert client.post("/api/workspaces", json={"name": "Invalid", "owner_session_id": "0" * 32}).status_code == 404
    assert client.get("/api/workspaces").json()["workspaces"] == before


def test_api_only_chat_delete_removes_owned_sources_and_keeps_shared_files(client):
    sid, ws = owned(client)
    current = service(client)
    doc = upload(client, "Owned private note", "owned.txt", ws)
    shared = upload(client, "Shared note", "shared.txt")
    original = current._path(ws, doc["id"], "txt")
    assert original.exists()
    assert client.delete(f"/api/sessions/{sid}").status_code == 204
    assert not original.exists() and current.store.get_document(doc["id"]) is None
    assert current.store.get_workspace(ws) is None
    assert current.store.get_document(shared["id"]) is not None
    assert current.store.cleanup_count() == 0
    assert client.delete(f"/api/sessions/{sid}").status_code == 404


def test_legacy_chat_name_never_authorizes_destructive_cleanup(client):
    current = service(client)
    sid = current.storage.create_session()["id"]
    ws = current.create_workspace(f"chat:{sid}")["id"]
    doc = upload(client, "Legacy possibly shared note", "legacy.txt", ws)
    assert "owner_session_id" not in current.workspace(ws)
    assert client.delete(f"/api/sessions/{sid}").status_code == 204
    assert current.store.get_document(doc["id"]) is not None
    assert current._path(ws, doc["id"], "txt").exists()


def test_failed_original_cleanup_is_inaccessible_and_retried_after_restart(client, monkeypatch, caplog):
    sid, ws = owned(client)
    current = service(client)
    doc = upload(client, "Private cleanup content", "private-name.txt", ws)
    original = current._path(ws, doc["id"], "txt")
    unlink = Path.unlink

    def unavailable(path, *args, **kwargs):
        if path == original:
            raise PermissionError("PRIVATE path detail")
        return unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unavailable)
    assert client.delete(f"/api/sessions/{sid}").status_code == 204
    assert current.store.get_document(doc["id"]) is None and original.exists()
    assert client.get(f"/api/documents?workspace_id={ws}").status_code == 404
    assert client.get("/api/workspaces").json()["pending_cleanup"] == 1
    operation, = current.store.pending_cleanup()
    assert operation["attempts"] == 1 and operation["last_error"] == "file_unavailable"
    assert "PRIVATE" not in caplog.text and str(original) not in caplog.text and "private-name" not in caplog.text
    monkeypatch.setattr(Path, "unlink", unlink)
    restarted = create_app(current.settings, callbacks=[], rag_settings=current.rag).state.services.documents
    try:
        assert not original.exists() and restarted.store.cleanup_count() == 0
    finally:
        restarted.close()


def test_individual_file_deletion_also_queues_failed_cleanup(client, monkeypatch):
    current = service(client)
    doc = upload(client, "Individual private note", "note.txt")
    original = current._path("default", doc["id"], "txt")
    unlink = Path.unlink

    def unavailable(path, *args, **kwargs):
        if path == original:
            raise OSError("injected")
        return unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unavailable)
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204
    assert current.store.get_document(doc["id"]) is None and current.store.cleanup_count() == 1
    monkeypatch.setattr(Path, "unlink", unlink)
    current.retry_cleanup()
    assert not original.exists() and current.store.cleanup_count() == 0


def test_chat_delete_storage_failure_rolls_back_sources_and_cleanup_queue(client):
    sid, ws = owned(client)
    current = service(client)
    doc = upload(client, "Owned note", "note.txt", ws)
    with current.store._conn() as conn:
        conn.execute("CREATE TRIGGER injected_failure BEFORE DELETE ON rag_chunks "
                     "BEGIN SELECT RAISE(ABORT,'injected'); END")
    with pytest.raises(sqlite3.IntegrityError):
        client.delete(f"/api/sessions/{sid}")
    assert current.storage.session_exists(sid)
    assert current.store.get_document(doc["id"]) is not None
    assert current.store.cleanup_count() == 0


def test_delete_wins_over_upload_that_is_still_extracting(client, monkeypatch):
    from app.rag import service as module

    sid, ws = owned(client)
    current = service(client)
    reached = threading.Event()
    release = threading.Event()
    extract = module.validate_and_extract

    def delayed(*args, **kwargs):
        result = extract(*args, **kwargs)
        reached.set()
        assert release.wait(5)
        return result

    monkeypatch.setattr(module, "validate_and_extract", delayed)
    monkeypatch.setattr(current.embedder, "embed_documents", lambda *a: pytest.fail("deleted workspace must not embed"))
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, "/api/documents", data={"workspace_id": ws},
                             files={"file": ("late.txt", b"Late note", "text/plain")})
        assert reached.wait(5)
        try:
            assert client.delete(f"/api/sessions/{sid}").status_code == 204
        finally:
            release.set()
        assert future.result(timeout=5).status_code == 404
    assert current.store.list_documents(ws) == [] and not list((current.files_dir / ws).glob("*"))
