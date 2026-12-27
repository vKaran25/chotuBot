"""Document budgets apply to whole input units and one bounded model invocation."""
from contextvars import ContextVar
import threading

import pytest
from pydantic import Field, SecretStr

from app.agent.budget import DOCUMENT_INPUT_CHARACTERS, DOCUMENT_OUTPUT_TOKENS, DocumentCalls
from app.agent.graph import system_prompt
from app.errors import ChatError
from app.models.fakes import ScriptedChatModel
from app.rag.answer import DocumentTurn
from app.rag.retriever import Hit
from tests.test_p3_retrieval import client, service, upload
from tests.test_streaming import SSE, events


def test_input_packing_preserves_whole_recent_exchanges():
    turn = DocumentTurn([Hit("c", "d", "file.txt", "Evidence text.", {}, 1)], "demo", "Question")
    history = [
        {"role": "user", "content": "Old question"}, {"role": "assistant", "content": "x" * 32_000},
        {"role": "user", "content": "Recent question"}, {"role": "assistant", "content": "Recent answer"},
    ]
    packed = turn.pack_history(history, system_prompt(False))
    assert packed == history[-2:]
    assert sum(len(row["content"]) for row in packed) + len(system_prompt(False)) + len(turn.model_input(turn.question)) <= 32_000


def test_oversized_current_evidence_is_not_silently_truncated():
    source = "x" * DOCUMENT_INPUT_CHARACTERS
    turn = DocumentTurn([Hit("c", "d", "file.txt", source, {}, 1)], "demo", "Question")
    with pytest.raises(ChatError) as caught:
        turn.pack_history([], system_prompt(False))
    assert caught.value.code == "document_context_too_large" and turn.hits[0].text == source


def test_bounded_call_preserves_context_and_recovers_after_timeout():
    marker = ContextVar("document_budget_test", default=None)
    token = marker.set("request-scope")
    worker = DocumentCalls(timeout=.01)
    started, release = threading.Event(), threading.Event()

    def slow():
        assert marker.get() == "request-scope"
        started.set()
        assert release.wait(5)
        return "late result"

    try:
        with pytest.raises(ChatError) as caught:
            worker.invoke(slow)
        assert caught.value.code == "document_generation_timeout" and started.is_set()
        with pytest.raises(ChatError) as caught:
            worker.invoke(lambda: "not submitted")
        assert caught.value.code == "document_generation_busy"
        pending = worker._pending
        release.set()
        assert pending.result(timeout=5) == "late result"
        assert worker.invoke(lambda: marker.get()) == "request-scope"
    finally:
        release.set()
        marker.reset(token)
        worker.close()


def test_document_provider_receives_output_cap_but_plain_chat_remains_separate(client, monkeypatch):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    current.settings.provider = "nim"
    current.set_consent("default", True)

    class Capture(ScriptedChatModel):
        options: list = Field(default_factory=list)

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            self.options.append(kwargs)
            return super()._generate(messages, stop, run_manager, **kwargs)

    models = []

    def factory(*args):
        model = Capture(script=[{"content": "A supported answer [1]."}])
        models.append(model)
        return model

    monkeypatch.setattr(current.chat_service, "model_factory", factory)
    assert client.post("/api/chat", json={"message": "ERR_AUTH_42", "use_documents": True}).status_code == 200
    assert models[-1].options == [{"max_tokens": DOCUMENT_OUTPUT_TOKENS}]
    assert client.post("/api/chat", json={"message": "Plain general question"}).status_code == 200
    assert models[-1].options == [{}]


def test_nim_document_constructor_sets_transport_and_output_limits(settings, monkeypatch):
    import langchain_nvidia_ai_endpoints
    from app.models.provider import build_chat_model
    from tests.conftest import TEST_KEY

    settings.provider = "nim"
    settings.nvidia_api_key = SecretStr(TEST_KEY)
    captured = []
    monkeypatch.setattr(langchain_nvidia_ai_endpoints, "ChatNVIDIA", lambda **kwargs: captured.append(kwargs))
    build_chat_model(settings, settings.load_models()[0].id, document_budget=True)
    assert captured[0]["max_completion_tokens"] == 2048 and captured[0]["timeout"] == 60


def test_known_provider_output_budget_violation_never_saves_answer(client, monkeypatch):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    current.settings.provider = "nim"
    current.set_consent("default", True)
    model = ScriptedChatModel(script=[{"content": "Oversized answer [1]", "input_tokens": 2, "output_tokens": 2049}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    response = client.post("/api/chat", json={"message": "ERR_AUTH_42", "use_documents": True})
    assert response.status_code == 502 and response.json()["error"]["code"] == "document_generation_output_limit"
    assert current.storage.list_sessions() == []
    assert current.storage.list_usage()[0]["output_tokens"] == 2049


@pytest.mark.parametrize("stream", [False, True])
def test_api_timeout_never_saves_late_answer_or_resends(client, monkeypatch, stream):
    current = service(client)
    upload(client, "ERR_AUTH_42 reset switch", "manual.txt")
    current.settings.provider = "nim"
    current.set_consent("default", True)
    current.chat_service.document_calls.timeout = .05
    entered, release = threading.Event(), threading.Event()

    class Slow(ScriptedChatModel):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            entered.set()
            assert release.wait(5)
            return super()._generate(messages, stop, run_manager, **kwargs)

    model = Slow(script=[{"content": "Late answer [1]."}])
    monkeypatch.setattr(current.chat_service, "model_factory", lambda *a: model)
    payload = {"message": "ERR_AUTH_42", "use_documents": True}
    try:
        response = client.post("/api/chat", headers=SSE if stream else {}, json=payload)
        if stream:
            assert events(response)[-1]["error"]["code"] == "document_generation_timeout"
        else:
            assert response.status_code == 504
            assert response.json()["error"]["code"] == "document_generation_timeout"
        assert entered.is_set() and current.storage.list_sessions() == []
        busy = client.post("/api/chat", json=payload)
        assert busy.status_code == 503 and busy.json()["error"]["code"] == "document_generation_busy"
        pending = current.chat_service.document_calls._pending
        release.set()
        pending.result(timeout=5)
        assert model._i == 1 and current.storage.list_sessions() == []
        assert len(current.storage.list_usage()) == 2
    finally:
        release.set()
