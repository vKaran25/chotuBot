"""Exercise actual HTTP routes and preserve retrieval even when generation fails."""
from dataclasses import replace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.agent.graph import MalformedModelOutput
from app.config import Settings
from app.main import create_app
from app.rag.config import RagSettings
from evals.capture import capture_one
from evals.run_rag import load_dataset


def setup(tmp_path):
    settings = Settings(_env_file=None, CHOTU_PROVIDER="demo", NVIDIA_API_KEY=None,
                        CHOTU_DB_PATH=tmp_path / "capture.sqlite3")
    rag = RagSettings(_env_file=None, CHOTU_EMBEDDER="hash", CHOTU_RAG_DIR=tmp_path / "rag")
    app = create_app(settings, rag_settings=rag, callbacks=[])
    client = TestClient(app, base_url="http://127.0.0.1")
    doc = client.post("/api/documents", files={"file": ("fixture.md", b"# Fixture\npinned support text")}).json()
    report = {"workspace_id": "default", "model": settings.default_model,
              "document_ids": {"fixture-source": doc["id"]}}
    case = {**load_dataset()[0][0], "question": "What does the fixture document say?"}
    return client, app.state.services, report, case


def test_capture_has_ranked_context_exact_input_and_usage(tmp_path):
    client, services, report, case = setup(tmp_path)
    with client:
        result = capture_one(client, services, case, report)
    assert result["status"] == "completed"
    trace = result["trace"]
    assert trace["ranked_hits"] and trace["delivered_hits"]
    assert trace["score_type"] == "cosine_similarity"
    assert "<excerpts>" in trace["model_input"]
    assert trace["usage_records"] and trace["resources"][0]["end_to_end_seconds"] > 0


def test_fallback_and_failed_answer_do_not_erase_ranked_retrieval(tmp_path):
    client, services, report, case = setup(tmp_path)
    docs = services.documents
    original = docs.retriever.retrieve
    def weak(*args, **kwargs):
        return [replace(h, score=-1.0) for h in original(*args, **kwargs)]
    with client, patch.object(docs.retriever, "retrieve", weak), \
         patch.object(services.chat, "chat", side_effect=MalformedModelOutput()):
        result = capture_one(client, services, case, report)
    assert result["status"] == "error" and result["error_code"] == "malformed_model_output"
    trace = result["trace"]
    assert trace["ranked_hits"][0]["score"] == -1
    assert trace["fallback"] is True and trace["delivered_hits"][0]["score"] == 0
    assert trace["retrieval_seconds"] is not None
    assert trace["resources"][0]["end_to_end_seconds"] > 0
