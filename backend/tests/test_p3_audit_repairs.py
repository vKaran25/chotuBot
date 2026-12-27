"""Synthetic audit regressions; no audit corpus, private storage or paid calls."""
import pytest
from langchain_core.messages import AIMessage

from app.models.fakes import ScriptedChatModel
from tests.test_p3_retrieval import client, service, upload
from tests.test_rag_api import RecordingModel
from tests.test_streaming import SSE, events


@pytest.mark.parametrize("question", [
    "hi can you read and tell about thsi document synthetic.txt",
    'Please review this file "synthetic.txt"',
    "Explain synthetic.txt",
])
def test_named_overview_delivers_source_not_local_refusal(client, monkeypatch, question):
    upload(client, "SYNTHETIC_START A telescope records observations. SYNTHETIC_END", "synthetic.txt")
    current = service(client)
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a, **kw: [])
    turn = current._turn(question, None, "default")
    assert turn.hits and "SYNTHETIC_END" in turn.model_input(question)


@pytest.mark.parametrize("question", [
    "What salary is in this document synthetic.txt?",
    "Summarize quantum_xylophone_secret in synthetic.txt",
])
def test_named_factual_constraints_never_turn_into_overviews(client, monkeypatch, question):
    upload(client, "A telescope records observations.", "synthetic.txt")
    monkeypatch.setattr(service(client).retriever, "retrieve", lambda *a, **kw: [])
    assert not service(client)._turn(question, None, "default").hits


@pytest.mark.parametrize("stream", [False, True])
def test_scoped_search_omits_filename_but_preserves_constraints_and_original(client, monkeypatch, stream):
    doc = upload(client, "Ticket TKT_902 is not approved for 2028.", "support tickets.txt")
    upload(client, "Ticket TKT_902 is approved for 2028.", "other.txt")
    current = service(client)
    current.settings.provider = "nim"
    model = RecordingModel(script=[{"content": "It is not approved [1]."}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    retrieve = current.retriever.retrieve
    seen = []

    def capture(ws, query, k, **scope):
        seen.append((query, scope))
        return retrieve(ws, query, k, **scope)

    monkeypatch.setattr(current.retriever, "retrieve", capture)
    question = 'In "support tickets.txt", is TKT_902 not approved for 2028 according to Section 2?'
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": question, "use_documents": True})
    assert response.status_code == 200
    body = events(response)[-1]["response"] if stream else response.json()
    assert "support tickets.txt" not in seen[0][0]
    assert all(term in seen[0][0] for term in ["TKT_902", "not", "2028", "Section 2"])
    assert seen[0][1]["document_ids"] == frozenset({doc["id"]})
    assert question in model.seen[0][-1].content
    assert client.get(f"/api/sessions/{body['session_id']}").json()["messages"][-2]["content"] == question


@pytest.mark.parametrize("stream", [False, True])
def test_no_evidence_system_prompt_does_not_advertise_disabled_tools(client, monkeypatch, stream):
    current = service(client)
    current.settings.provider = "nim"
    model = RecordingModel(script=[{"content": "Please clarify what you mean."}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    monkeypatch.setattr(current.retriever, "retrieve", lambda *a, **kw: [])
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "What is the subscription price for a sorting algorithm?", "use_documents": True})
    assert response.status_code == 200
    system = model.seen[0][0].content
    assert "No tools are available" in system
    assert "exactly two read-only tools" not in system
    assert "get_project_status" not in system
    assert "different question" in model.seen[0][-1].content


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("content", ["", "The comparison starts but"])
def test_length_finish_never_saves_or_retries_incomplete_answer(client, monkeypatch, stream, content):
    upload(client, "ERR_RADIO_17 requires a receiver reset.", "radio.txt")
    current = service(client)
    current.settings.provider = "nim"
    model = ScriptedChatModel(script=[AIMessage(
        content=content, response_metadata={"finish_reason": "length"},
        usage_metadata={"input_tokens": 11, "output_tokens": 2048, "total_tokens": 2059})])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "Explain ERR_RADIO_17", "use_documents": True})
    if stream:
        assert events(response)[-1]["error"]["code"] == "document_generation_incomplete"
        assert not any(event["type"] == "done" for event in events(response))
    else:
        assert response.status_code == 502
        assert response.json()["error"]["code"] == "document_generation_incomplete"
    assert not current.storage.list_sessions()
    assert model._i == 1
    assert current.storage.list_usage()[0]["output_tokens"] == 2048


def test_nemotron_budget_disables_thinking_without_changing_plain_chat(settings, monkeypatch):
    import langchain_nvidia_ai_endpoints
    from app.models.provider import build_chat_model
    from app.config import ModelInfo

    model_id = "nvidia/nemotron-3.5-lightning-30b-a3b"
    monkeypatch.setattr(type(settings), "load_models", lambda self: [
        ModelInfo(id=model_id, label="Test", tool_capable=True)])
    captured = []
    monkeypatch.setattr(langchain_nvidia_ai_endpoints, "ChatNVIDIA", lambda **kw: captured.append(kw))
    build_chat_model(settings, model_id, document_budget=True)
    assert captured[-1]["model_kwargs"]["chat_template_kwargs"] == {"enable_thinking": False}
    assert captured[-1]["max_completion_tokens"] == 2048
    build_chat_model(settings, model_id)
    assert "model_kwargs" not in captured[-1]


def test_installed_nim_adapter_forwards_thinking_flag_in_request_payload(settings, monkeypatch):
    import requests
    from app.models.provider import build_chat_model

    monkeypatch.setattr(requests.Session, "get", lambda *a, **kw: pytest.fail("no model discovery"))
    model = build_chat_model(settings, "nvidia/nemotron-3.5-lightning-30b-a3b", document_budget=True)
    payload = model._get_payload([{"role": "user", "content": "Question"}], stop=None, max_tokens=2048)
    assert payload["chat_template_kwargs"] == {"enable_thinking": False}
    assert payload["max_tokens"] == 2048


@pytest.mark.parametrize("stream", [False, True])
def test_natural_stop_at_exact_budget_is_not_misclassified_as_truncated(client, monkeypatch, stream):
    upload(client, "ERR_RADIO_17 requires a receiver reset.", "radio.txt")
    current = service(client)
    current.settings.provider = "nim"
    model = ScriptedChatModel(script=[AIMessage(
        content="Reset the receiver [1].", response_metadata={"finish_reason": "stop"},
        usage_metadata={"input_tokens": 11, "output_tokens": 2048, "total_tokens": 2059})])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    response = client.post("/api/chat", headers=SSE if stream else {}, json={
        "message": "Explain ERR_RADIO_17", "use_documents": True})
    assert response.status_code == 200
    body = events(response)[-1]["response"] if stream else response.json()
    assert body["citations"] and current.storage.list_sessions()


def test_duplicate_delivery_slots_are_reused_without_merging_distinct_numbers(client, monkeypatch):
    from app.rag.retriever import Hit

    retriever = service(client).retriever
    retriever.reranker = None
    repeated = "The observatory publishes a monthly calibration report with 120 observations."
    texts = [repeated, repeated, repeated, repeated, repeated,
             "The observatory publishes a monthly calibration report with 140 observations.",
             "Of the observations, 18 were repeated twice and 7 were repeated three times."]
    hits = [Hit(str(i), "doc", "report.txt", text, {}, .9,
                scores={"cosine": .9}) for i, text in enumerate(texts)]
    monkeypatch.setattr(retriever.dense, "retrieve", lambda *a: hits)
    monkeypatch.setattr(retriever.lexical, "retrieve", lambda *a: [])
    monkeypatch.setattr(retriever.dense.store, "get_chunks", lambda ids: {
        cid: {"workspace_id": "default", "index_version": retriever.dense.store.index_version,
              "embedder": retriever.dense.embedder.name} for cid in ids})
    found = retriever.retrieve("default", "How many observations and repeats?", 5)
    assert len(found) == 3
    assert any("140" in h.text for h in found) and any("18" in h.text for h in found)
    assert sum(h.text == repeated for h in found) == 1
    assert "duplicate_passage" in {r["reason"] for r in retriever.diagnostics()["rejected"]}


def test_identical_text_under_different_source_contexts_is_not_dropped(client, monkeypatch):
    from app.rag.retriever import Hit

    retriever = service(client).retriever
    retriever.reranker = None
    hits = [
        Hit("1", "left", "left.txt", "The limit is 120.", {}, .9, "Requests",
            scores={"cosine": .9}),
        Hit("2", "right", "right.txt", "The limit is 120.", {}, .9, "Requests",
            scores={"cosine": .9}),
        Hit("3", "left", "left.txt", "The limit is 120.", {}, .9, "Connections",
            scores={"cosine": .9}),
    ]
    monkeypatch.setattr(retriever.dense, "retrieve", lambda *a: hits)
    monkeypatch.setattr(retriever.lexical, "retrieve", lambda *a: [])
    monkeypatch.setattr(retriever.dense.store, "get_chunks", lambda ids: {
        cid: {"workspace_id": "default", "index_version": retriever.dense.store.index_version,
              "embedder": retriever.dense.embedder.name} for cid in ids})
    assert len(retriever.retrieve("default", "What are the limits?", 5)) == 3
