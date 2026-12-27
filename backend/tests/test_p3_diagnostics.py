"""P3-OBS-01: request lifecycle across JSON, SSE and failures."""
import asyncio
from collections import deque
import json
import time

import pytest

from app.models.fakes import ProviderOutage
from app.observability.diagnostics import ChatDiagnostics, current_chat
from tests.helpers import call, make_client, text


@pytest.mark.parametrize("stream", [False, True])
def test_request_includes_retrieval_and_distinguishes_local_refusal(settings, monkeypatch, stream):
    client, factory = make_client(settings)
    docs = client.app.state.services.documents
    docs.set_consent("default", True)

    def slow_search(*args):
        time.sleep(0.04)
        return []

    monkeypatch.setattr(docs.retriever, "retrieve", slow_search)
    result = client.post("/api/chat", json={"message": "PRIVATE_SENTINEL", "use_documents": True},
                         headers={"Accept": "text/event-stream"} if stream else {})
    body = json.loads(result.text.strip().split("\n\n")[-1][6:])["response"] if stream else result.json()
    assert body["usage"]["latency_ms"] >= 35
    record, = client.app.state.chat_diagnostics
    assert record["request_id"] == result.headers["x-request-id"] == body["request_id"]
    assert record["route"] == "documents" and record["source"] == "fixed_refusal"
    assert record["provider_calls"] == factory.built == 0
    assert record["total_ms"] >= body["usage"]["latency_ms"]
    assert record["tokens"] is None and record["outcome"] == "ok"
    assert (record["first_delta_ms"] is not None) == stream
    assert "PRIVATE_SENTINEL" not in str(record)


def test_rejected_requests_are_diagnosed_without_usage(settings):
    client, factory = make_client(settings)
    client.put("/api/workspaces/default/consent", json={"allowed": False})
    for payload, code in [({"message": ""}, "invalid_request"),
                          ({"message": "private", "use_documents": True}, "document_consent_required")]:
        response = client.post("/api/chat", json=payload)
        record = client.app.state.chat_diagnostics[-1]
        assert record["request_id"] == response.headers["x-request-id"]
        assert record["outcome"] == "error" and record["error_code"] == code
        assert record["provider_calls"] == 0
    assert len(client.app.state.chat_diagnostics) == 2
    assert not factory.built and not client.get("/api/usage").json()["records"]


def test_tool_rounds_and_stream_error_have_separate_outcomes(settings):
    client, _ = make_client(settings, [call("get_project_status", {"project": "atlas"}), text("done")],
                            [ProviderOutage("PRIVATE_SENTINEL")])
    first = client.post("/api/chat", json={"message": "status of atlas"})
    second = client.post("/api/chat", json={"message": "hello"}, headers={"Accept": "text/event-stream"})
    ok, failed = client.app.state.chat_diagnostics
    assert ok["request_id"] == first.json()["request_id"] and ok["provider_calls"] == 2
    assert ok["tokens"] == 43 and ok["source"] == "provider"
    assert second.status_code == 200 and failed["outcome"] == "error"
    assert failed["request_id"] == second.headers["x-request-id"]
    assert failed["error_code"] == "provider_unavailable" and failed["provider_calls"] == 1
    assert failed["tokens"] is None and "PRIVATE_SENTINEL" not in str(failed)


def test_disconnect_records_one_outcome_and_resets_context():
    records = deque(maxlen=50)

    async def disconnected():
        return {"type": "http.disconnect"}

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200})
        await receive()

    async def send(event):
        assert current_chat.get() is not None

    async def run():
        await ChatDiagnostics(app, records)({"type": "http", "method": "POST", "path": "/api/chat"},
                                            disconnected, send)
        assert current_chat.get() is None

    asyncio.run(run())
    record, = records
    assert record["error_code"] == "client_disconnected"
    assert record["outcome"] == "error" and record["provider_calls"] == 0


@pytest.mark.parametrize("path", ["/api/chat", "/api/documents"])
def test_diagnostic_write_failure_preserves_response(path):
    class BrokenRecords:
        def append(self, record):
            raise OSError("unavailable")

    sent = []

    async def send(event):
        sent.append(event)

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200})
        await send({"type": "http.response.body", "body": b"ok"})

    asyncio.run(ChatDiagnostics(app, BrokenRecords(), upload_records=BrokenRecords())(
        {"type": "http", "method": "POST", "path": path}, None, send))
    assert sent[-1]["body"] == b"ok"


def test_demo_and_failure_before_model_invocation(settings):
    from app.main import create_app
    from fastapi.testclient import TestClient

    for provider, status, source in [("demo", 200, "demo"), ("nim", 503, "none")]:
        settings.provider = provider
        settings.nvidia_api_key = None
        with TestClient(create_app(settings, callbacks=[]), base_url="http://localhost") as client:
            response = client.post("/api/chat", json={"message": "hi"})
            assert response.status_code == status
            record, = client.app.state.chat_diagnostics
            assert record["source"] == source and record["provider_calls"] == 0
            assert record["error_code"] == (None if provider == "demo" else "missing_api_key")
