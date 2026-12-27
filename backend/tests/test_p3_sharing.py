"""Cloud disclosure guards use scripted models and disposable provenance only."""
import json

import pytest

from app.main import create_app
from app.models.fakes import ScriptedChatModel
from tests.test_p3_retrieval import client, service, upload
from tests.test_streaming import SSE, events


def cloud(client, monkeypatch):
    current = service(client)
    current.settings.provider = "nim"
    built = []

    def factory(*args):
        model = ScriptedChatModel(script=[{"content": "A supported answer [1]."}])
        built.append(model)
        return model

    monkeypatch.setattr(current.chat_service, "model_factory", factory)
    return current, built


@pytest.mark.parametrize("stream", [False, True])
def test_new_workspace_can_answer_without_explicit_grant(client, monkeypatch, stream):
    current, built = cloud(client, monkeypatch)
    workspace = current.create_workspace("Default sharing")
    assert workspace["sharing"]["allowed"] is True
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt", workspace["id"])
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "ERR_AUTH_42", "use_documents": True, "workspace_id": workspace["id"]})
    body = events(response)[-1]["response"] if stream else response.json()
    assert response.status_code == 200 and body["citations"] and len(built) == 1


@pytest.mark.parametrize("stream", [False, True])
def test_revoked_document_history_blocks_plain_cloud_turn_before_model_build(client, monkeypatch, stream):
    doc = upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    current, built = cloud(client, monkeypatch)
    current.set_consent("default", True)
    result = client.post("/api/chat", json={"message": "ERR_AUTH_42", "use_documents": True}).json()
    sid = result["session_id"]
    assert len(built) == 1 and result["citations"]
    # Plain answers inherit provenance even after the original quoted exchange leaves recent history.
    for _ in range(11):
        assert client.post("/api/chat", json={"message": "Continue explaining", "session_id": sid}).status_code == 200
    with current.store._conn() as conn:
        row = conn.execute("SELECT document_provenance FROM messages ORDER BY id DESC LIMIT 1").fetchone()
    assert json.loads(row[0]) == [{"workspace_id": "default", "document_ids": [doc["id"]]}]
    current.set_consent("default", False)
    before = len(built)
    response = client.post("/api/chat", headers=SSE if stream else {}, json={"message": "Continue", "session_id": sid})
    assert response.status_code == 409 and response.json()["error"]["code"] == "document_consent_required"
    assert len(built) == before
    local = client.post("/api/chat", json={"message": "list files", "session_id": sid, "use_documents": True})
    assert local.status_code == 200 and len(built) == before


def test_deleted_source_cannot_be_reintroduced_from_history(client, monkeypatch):
    doc = upload(client, "ERR_AUTH_42 PRIVATE_HISTORY", "manual.txt")
    current, built = cloud(client, monkeypatch)
    current.set_consent("default", True)
    first = client.post("/api/chat", json={"message": "ERR_AUTH_42", "use_documents": True}).json()
    current.delete("default", doc["id"])
    response = client.post("/api/chat", json={"message": "Continue", "session_id": first["session_id"]})
    assert response.status_code == 409 and response.json()["error"]["code"] == "history_consent_required"
    assert len(built) == 1


@pytest.mark.parametrize("stream", [False, True])
def test_revocation_after_preparation_blocks_actual_dispatch(client, monkeypatch, stream):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    current, _ = cloud(client, monkeypatch)
    current.set_consent("default", True)
    model = ScriptedChatModel(script=[{"content": "Must not be generated [1]."}])

    def revoke(*args):
        current.set_consent("default", False)
        return model

    monkeypatch.setattr(current.chat_service, "model_factory", revoke)
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "ERR_AUTH_42", "use_documents": True})
    if stream:
        assert events(response)[-1]["error"]["code"] == "document_consent_required"
    else:
        assert response.status_code == 409
    assert model._i == 0 and current.storage.list_sessions() == []
    assert client.app.state.chat_diagnostics[-1]["provider_calls"] == 0


def test_legacy_grants_require_reconfirmation_but_new_explicit_grants_survive_restart(client):
    current = service(client)
    current.set_consent("default", True)
    with current.store._conn() as conn:
        conn.execute("ALTER TABLE rag_workspaces DROP COLUMN sharing_origin")
    restarted = create_app(current.settings, callbacks=[], rag_settings=current.rag).state.services.documents
    try:
        assert restarted.workspace("default")["sharing"]["allowed"] is False
        restarted.set_consent("default", True)
    finally:
        restarted.close()
    again = create_app(current.settings, callbacks=[], rag_settings=current.rag).state.services.documents
    try:
        assert again.workspace("default")["sharing"]["allowed"] is True
    finally:
        again.close()


def test_unattributable_legacy_history_stays_local_and_does_not_launder_through_demo(client, monkeypatch):
    current = service(client)
    sid = current.storage.save_exchange(None, "Prior question", "Unattributed legacy answer", [], "legacy")
    with current.store._conn() as conn:
        conn.execute("UPDATE messages SET provenance_checked=0 WHERE session_id=?", (sid,))
    # A local continuation must carry the uncertainty forward, not mark it safe for a later provider.
    assert client.post("/api/chat", json={"message": "hello", "session_id": sid}).status_code == 200
    current, built = cloud(client, monkeypatch)
    response = client.post("/api/chat", json={"message": "Continue", "session_id": sid})
    assert response.status_code == 409 and response.json()["error"]["code"] == "history_consent_required"
    assert built == [] and current.storage.get_session(sid)["messages"]


def test_revocation_between_tool_steps_blocks_second_model_dispatch(client, monkeypatch):
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    current, _ = cloud(client, monkeypatch)
    current.set_consent("default", True)
    first = client.post("/api/chat", json={"message": "ERR_AUTH_42", "use_documents": True}).json()
    model = ScriptedChatModel(script=[
        {"content": "", "tool_calls": [{"name": "get_project_status", "args": {"project": "atlas"}, "id": "tool"}]},
        {"content": "Must not be generated."},
    ])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *args: model)
    execute = current.chat_service.registry.execute

    def revoked(*args):
        result = execute(*args)
        current.set_consent("default", False)
        return result

    monkeypatch.setattr(current.chat_service.registry, "execute", revoked)
    response = client.post("/api/chat", json={"message": "Project status", "session_id": first["session_id"]})
    assert response.status_code == 409 and model._i == 1
    assert len(current.storage.get_session(first["session_id"])["messages"]) == 2


def test_history_text_and_provenance_are_one_snapshot(client, monkeypatch):
    from tests.test_rag_api import RecordingModel

    current, _ = cloud(client, monkeypatch)
    sid = current.storage.create_session()["id"]
    model = RecordingModel(script=[{"content": "A safe general answer."}])

    def concurrent_save(*args):
        current.storage.save_exchange(sid, "Other request", "PRIVATE_HISTORY_RACE", [], "other-request",
                                      document_provenance=[{"unknown": True}])
        return model

    monkeypatch.setattr(current.chat_service, "model_factory", concurrent_save)
    response = client.post("/api/chat", json={"message": "Current general question", "session_id": sid})
    assert response.status_code == 200
    assert "PRIVATE_HISTORY_RACE" not in str(model.seen)
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: pytest.fail("unsafe history must block"))
    assert client.post("/api/chat", json={"message": "Continue", "session_id": sid}).status_code == 409
