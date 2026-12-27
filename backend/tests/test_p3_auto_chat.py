"""Screenshot regressions: synthetic attachments, scripted answers, no live calls."""
import pytest

from app.rag.answer import NO_EVIDENCE_REPLY
from app.rag.context import is_overview
from app.rag.service import _route
from tests.test_p3_retrieval import client, service, upload
from tests.test_rag_api import RecordingModel
from tests.test_streaming import SSE, events


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question", [
    "hi what is golbal warming and how does it affect you",
    "what did I ask earlier?",
])
def test_no_match_uses_one_call_with_same_chat_memory(client, monkeypatch, stream, question):
    current = service(client)
    upload(client, "Synthetic CV: Mira is an engineer.", "sample-cv.txt")
    current.settings.provider = "nim"
    sid = current.storage.save_exchange(None, "My name is Mira.", "Hello Mira.", [], "prior")
    other = current.storage.save_exchange(None, "OTHER_CHAT_SECRET", "Unrelated.", [], "other")
    assert other != sid
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a: [])
    model = RecordingModel(script=[{"content": "A general answer [1]."}])
    built = []

    def factory(*args):
        built.append(True)
        return model

    monkeypatch.setattr(current.chat_service, "model_factory", factory)
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": question, "session_id": sid, "use_documents": True})
    body = events(response)[-1]["response"] if stream else response.json()
    assert response.status_code == 200
    assert body["message"]["content"] != NO_EVIDENCE_REPLY
    assert body["citations"] == [] and "[1]" not in body["message"]["content"]
    assert built == [True] and len(model.seen) == 1
    prompt = "\n".join(str(message.content) for message in model.seen[0])
    assert "My name is Mira." in prompt and question in prompt
    assert "OTHER_CHAT_SECRET" not in prompt and "Synthetic CV" not in prompt
    assert "No accepted document evidence" in prompt
    assert client.get(f"/api/sessions/{sid}").json()["messages"][-2]["content"] == question


@pytest.mark.parametrize("stream", [False, True])
def test_informal_overview_uses_bounded_source_context(client, monkeypatch, stream):
    assert is_overview("hi tell me about this stuff")
    upload(client, "Synthetic CV: Mira is an engineer.", "sample-cv.txt")
    current = service(client)
    current.settings.provider = "nim"
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a: [])
    model = RecordingModel(script=[{"content": "Mira is an engineer [1]."}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "hi tell me about this stuff", "use_documents": True})
    body = events(response)[-1]["response"] if stream else response.json()
    assert response.status_code == 200 and body["citations"]
    assert len(model.seen) == 1
    assert "Synthetic CV" in str(model.seen[0][-1].content)
    assert not is_overview("hi tell me about this file's tuition fee")


@pytest.mark.parametrize("stream", [False, True])
def test_explicit_unsupported_file_question_still_refuses_without_call(client, monkeypatch, stream):
    current = service(client)
    upload(client, "Synthetic CV: Mira is an engineer.", "sample-cv.txt")
    current.settings.provider = "nim"
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a: [])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: pytest.fail("unchecked fallback"))
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "What tuition fee is listed in this file?", "use_documents": True})
    body = events(response)[-1]["response"] if stream else response.json()
    assert body["message"]["content"] == NO_EVIDENCE_REPLY and not body["citations"]


def test_chat_recall_does_not_search_a_similarly_named_attachment(client, monkeypatch):
    current = service(client)
    upload(client, "My name is Rowan. This is an unrelated sample CV.", "sample-cv.txt")
    current.settings.provider = "nim"
    sid = current.storage.save_exchange(None, "My name is Mira.", "Hello Mira.", [], "prior")
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a: pytest.fail("recall searched CV"))
    model = RecordingModel(script=[{"content": "You told me your name is Mira."}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    response = client.post("/api/chat", json={
        "message": "what is my name?", "session_id": sid, "use_documents": True})
    assert response.status_code == 200 and not response.json()["citations"]
    prompt = str(model.seen[0])
    assert "Mira" in prompt and "Rowan" not in prompt
    assert _route("in general, what is global warming and how does it affect you?")[0] == "general"


@pytest.mark.parametrize("stream", [False, True])
def test_no_match_cannot_bypass_revoked_document_history(client, monkeypatch, stream):
    current = service(client)
    current.settings.provider = "nim"
    source = current.create_workspace("Previously shared")
    doc = upload(client, "SYNTHETIC_PRIVATE_HISTORY", "prior.txt", source["id"])
    sid = current.storage.save_exchange(
        None, "Earlier file question", "SYNTHETIC_PRIVATE_HISTORY", [], "prior",
        document_provenance=[{"workspace_id": source["id"], "document_ids": [doc["id"]]}])
    current.set_consent(source["id"], False)
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a: [])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: pytest.fail("revoked history shared"))
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "Explain global warming", "session_id": sid, "use_documents": True})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_consent_required"


def test_no_match_uses_existing_single_call_budget(client, monkeypatch):
    current = service(client)
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a: [])
    turn = current._turn("Explain global warming", None, "default")
    assert turn.budgeted and not turn.allow_tools and not turn.hits


@pytest.mark.parametrize("greeting", ["hi", "hi,", "hi there!", "hello there", "hey there,"])
def test_greeting_normalization_preserves_standalone_greetings(greeting):
    assert _route(greeting)[0] == "social"
