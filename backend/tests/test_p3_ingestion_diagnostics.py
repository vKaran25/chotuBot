"""Local upload diagnostics on generated content only."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time

from fastapi.testclient import TestClient

from app.main import create_app
from app.rag.config import RagSettings
from tests.test_p3_conversation import revision_notes


def client_for(settings):
    settings.provider = "demo"
    return TestClient(create_app(settings, callbacks=[], rag_settings=RagSettings(
        _env_file=None, CHOTU_EMBEDDER="hash", CHOTU_CHUNKER="structured")),
        base_url="http://localhost")


def test_upload_stage_coverage_and_no_content_retained(settings):
    with client_for(settings) as client:
        response = client.post("/api/documents", files={
            "file": ("PRIVATE_SENTINEL.pdf", revision_notes(), "application/pdf")})
        assert response.status_code == 201
        record, = client.app.state.upload_diagnostics
        assert record["request_id"] == response.headers["x-request-id"]
        assert record["outcome"] == "ok" and record["provider_calls"] == 0
        ingestion = record["ingestion"]
        assert ingestion["counts"]["total_pages"] == 40
        assert ingestion["counts"]["text_pages"] == 38
        assert ingestion["counts"]["no_text_pages"] == 2
        assert ingestion["counts"]["embedding_batches"] == 1
        assert ingestion["counts"]["chunks"] >= 38
        assert {"extraction", "chunking", "embedding", "lock_wait", "file_write",
                "storage", "index_rebuild"} <= ingestion["stages_ms"].keys()
        assert all(0 <= ms <= record["total_ms"] + 1 for ms in ingestion["stages_ms"].values())
        assert not client.app.state.chat_diagnostics
        serialized = json.dumps(record)
        assert not any(s in serialized for s in ("PRIVATE_SENTINEL", "AVL", "filename", "workspace_id"))


def test_upload_errors_retention_and_safe_diagnostic_failure(settings, monkeypatch):
    with client_for(settings) as client:
        records = client.app.state.upload_diagnostics
        assert isinstance(records, deque) and records.maxlen == 50
        for _ in range(52):
            response = client.post("/api/documents", files={"file": ("private.pdf", b"%PDF-bad", "application/pdf")})
            assert response.status_code == 422
        assert len(records) == 50
        assert records[-1]["error_code"] == "unreadable_pdf"
        assert records[-1]["ingestion"]["stages_ms"]["extraction"] >= 0
        assert records[-1]["ingestion"]["counts"] == {}
        assert all("private" not in json.dumps(r) for r in records)
        docs = client.app.state.services.documents
        monkeypatch.setattr(docs.indexes, "rebuild", lambda *a: (_ for _ in ()).throw(OSError("PRIVATE")))
        response = client.post("/api/documents", files={"file": ("notes.txt", b"local text", "text/plain")})
        assert response.status_code == 201
        assert records[-1]["ingestion"]["index_rebuild"] == "deferred"


def test_embedding_load_is_measured_once(settings, monkeypatch, tmp_path):
    import numpy as np
    import fastembed
    from app.observability.diagnostics import ChatRequestStats, current_chat
    from app.rag.embeddings import FastEmbedEmbedder

    class Model:
        def __init__(self, **kwargs):
            pass

        def embed(self, texts, batch_size):
            assert batch_size == 32
            return [np.ones(384)] * len(texts)

    monkeypatch.setattr(fastembed, "TextEmbedding", Model)
    embedder = FastEmbedEmbedder(tmp_path)
    for cold in (True, False):
        stats = ChatRequestStats()
        token = current_chat.set(stats)
        try:
            embedder.embed_documents(["private"] * 33)
        finally:
            current_chat.reset(token)
        assert stats.ingestion["embedding_cold_start"] == cold
        assert ("embedding_model_load" in stats.ingestion["stages_ms"]) == cold
        assert stats.ingestion["counts"]["embedding_batches"] == 2


def test_upload_lock_wait_is_measured(settings, monkeypatch):
    from app.rag import service

    extraction_done = threading.Event()
    extract = service.validate_and_extract

    def observed_extract(*args, **kwargs):
        result = extract(*args, **kwargs)
        extraction_done.set()
        return result

    monkeypatch.setattr(service, "validate_and_extract", observed_extract)
    with client_for(settings) as client, ThreadPoolExecutor(max_workers=1) as pool:
        with client.app.state.services.documents._mutate:
            future = pool.submit(client.post, "/api/documents",
                                 files={"file": ("notes.txt", b"local text", "text/plain")})
            assert extraction_done.wait(5)
            time.sleep(.05)
        assert future.result(timeout=5).status_code == 201
        record, = client.app.state.upload_diagnostics
        assert record["ingestion"]["stages_ms"]["lock_wait"] >= 30
