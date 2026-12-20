"""Messages/citations share a commit; lost responses reconcile by existing request ID."""
import sqlite3

import pytest

from app.rag.answer import DocumentTurn
from tests.test_p3_retrieval import client, service, upload
from tests.test_streaming import SSE, events


@pytest.mark.parametrize("stream", [False, True])
def test_saved_request_reconciles_without_model_resend(client, stream):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "ERR_AUTH_42 reset", "use_documents": True})
    body = events(response)[-1]["response"] if stream else response.json()
    request_id = response.headers["x-request-id"]
    recovered = client.get(f"/api/requests/{request_id}")
    assert recovered.status_code == 200 and recovered.json() == body
    assert len(service(client).storage.get_session(body["session_id"])["messages"]) == 2
    assert len(service(client).storage.list_usage()) == 1


def test_unknown_request_is_not_reported_saved(client):
    assert client.get("/api/requests/" + "0" * 32).status_code == 404
    assert client.get("/api/requests/not-an-id").status_code == 404


def test_reconciliation_retains_unknown_usage_as_null(client):
    current = service(client)
    request_id = "a" * 32
    current.storage.save_exchange(None, "question", "saved answer", [], request_id)
    result = client.get(f"/api/requests/{request_id}")
    assert result.status_code == 200 and result.json()["usage"] is None


def test_citation_failure_rolls_back_messages_and_new_session(client):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    current = service(client)
    with current.store._conn() as conn:
        conn.execute("CREATE TRIGGER fail_citation BEFORE INSERT ON rag_citations "
                     "BEGIN SELECT RAISE(ABORT,'injected citation failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        client.post("/api/chat", json={"message": "ERR_AUTH_42", "use_documents": True})
    assert current.storage.list_sessions() == []
    with current.store._conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM rag_citations").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0


@pytest.mark.parametrize("change", ["delete", "reindex"])
@pytest.mark.parametrize("stream", [False, True])
def test_source_change_mid_generation_never_commits_stale_exchange(client, monkeypatch, change, stream):
    current = service(client)
    doc = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    sid = current.storage.create_session()["id"]
    finalize = DocumentTurn.finalize

    def changed(turn, text):
        getattr(current, change)("default", doc["id"])
        return finalize(turn, text)

    monkeypatch.setattr(DocumentTurn, "finalize", changed)
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "ERR_AUTH_42", "session_id": sid, "use_documents": True})
    if stream:
        result = events(response)
        assert result[-1]["type"] == "error" and result[-1]["error"]["code"] == "source_changed"
        assert not any(event["type"] == "done" for event in result)
    else:
        assert response.status_code == 409 and response.json()["error"]["code"] == "source_changed"
    assert current.storage.get_session(sid)["messages"] == []
    assert current.store.session_citations(sid) == {}


def test_failure_after_citation_insert_rolls_back_both_sides(client, monkeypatch):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    sid = current.storage.create_session()["id"]
    add = current.store.add_citations

    def failed(*args, **kwargs):
        add(*args, **kwargs)
        raise OSError("injected after citations")

    monkeypatch.setattr(current.store, "add_citations", failed)
    with pytest.raises(OSError):
        client.post("/api/chat", json={"message": "ERR_AUTH_42", "session_id": sid, "use_documents": True})
    assert current.storage.get_session(sid)["messages"] == [] and current.store.session_citations(sid) == {}


def test_disconnected_document_stream_does_not_commit_preview(client):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    sid = current.storage.create_session()["id"]
    iterator = current.chat_stream("ERR_AUTH_42", sid, "default")
    assert next(iterator)["type"] == "delta"
    iterator.close()
    assert current.storage.get_session(sid)["messages"] == []
    assert current.store.session_citations(sid) == {}
    assert current.storage.list_usage()[0]["error_code"] == "client_disconnected"
