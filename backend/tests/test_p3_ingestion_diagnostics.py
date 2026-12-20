"""Local upload diagnostics on generated content only."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time
from io import BytesIO

from fastapi.testclient import TestClient
import pytest
from pypdf import PdfWriter
from pypdf._page import PageObject

from app.main import create_app
from app.rag.errors import DocumentError
from app.rag.extract import _extract_pdf, validate_and_extract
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


def test_pdf_coverage_persists_and_reindex_refreshes(settings, monkeypatch):
    from app.rag import pdf_process

    entry = pdf_process._ENTRY
    monkeypatch.setattr(pdf_process, "_ENTRY", """
from pypdf._page import PageObject
original = PageObject.extract_text
def failed(page, *args, **kwargs):
    text = original(page, *args, **kwargs)
    if 'Graph exercise 10:' in text:
        raise ValueError('PRIVATE parser detail')
    return text
PageObject.extract_text = failed
""" + entry)
    original = PageObject.extract_text

    def fail_one(page, *args, **kwargs):
        text = original(page, *args, **kwargs)
        if "Graph exercise 10:" in text:
            raise ValueError("PRIVATE parser detail")
        return text

    monkeypatch.setattr(PageObject, "extract_text", fail_one)
    with client_for(settings) as client:
        response = client.post("/api/documents", files={"file": ("notes.pdf", revision_notes(), "application/pdf")})
        assert response.status_code == 201
        doc = response.json()
        coverage = doc["extraction"]
        assert coverage["total_pages"] == 40 and coverage["text_pages"] == 37
        assert coverage["no_text_page_ranges"] == [[9, 9], [24, 24]]
        assert coverage["failed_page_ranges"] == [[10, 10]]
        assert coverage["warnings"] == ["no_text_pages", "page_extraction_failed"]
        assert "PRIVATE" not in response.text
        counts = client.app.state.upload_diagnostics[-1]["ingestion"]["counts"]
        assert (counts["text_pages"], counts["no_text_pages"], counts["failed_pages"]) == (37, 2, 1)
        inventory = client.post("/api/chat", json={"message": "list files", "use_documents": True}).json()
        assert "Extractable text: 37/40" in inventory["message"]["content"]
        assert "Extraction failed: pages 10" in inventory["message"]["content"]
        assert client.get("/api/documents").json()["documents"][0]["extraction"] == coverage
    # A fresh service must use saved coverage, not infer success from chunk count.
    with client_for(settings) as client:
        assert client.get("/api/documents").json()["documents"][0]["extraction"] == coverage
        monkeypatch.setattr(PageObject, "extract_text", original)
        monkeypatch.setattr(pdf_process, "_ENTRY", entry)
        refreshed = client.post(f"/api/documents/{doc['id']}/reindex").json()["extraction"]
        assert refreshed["text_pages"] == 38 and refreshed["failed_page_ranges"] == []


def test_pdf_failed_pages_retain_original_page_numbers(monkeypatch):
    original = PageObject.extract_text

    def fail_some(page, *args, **kwargs):
        text = original(page, *args, **kwargs)
        if any(f"Graph exercise {number}:" in text for number in (2, 3, 5)):
            raise ValueError("PRIVATE")
        return text

    monkeypatch.setattr(PageObject, "extract_text", fail_some)
    doc = _extract_pdf(revision_notes())
    assert doc.coverage()["failed_page_ranges"] == [[2, 3], [5, 5]]
    pages = {section.location["page"]: section.text for section in doc.sections}
    assert 2 not in pages and 3 not in pages and 5 not in pages
    assert "AVL trees" in pages[17] and "AVL deletion" in pages[38]


def test_wholly_failed_and_blank_pdfs_are_rejected(monkeypatch):
    out = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(out)
    with pytest.raises(DocumentError) as caught:
        _extract_pdf(out.getvalue())
    assert caught.value.code == "no_extractable_text"

    def fail(*args, **kwargs):
        raise ValueError("PRIVATE")

    monkeypatch.setattr(PageObject, "extract_text", fail)
    with pytest.raises(DocumentError) as caught:
        _extract_pdf(revision_notes())
    assert caught.value.code == "unreadable_pdf"
    assert "PRIVATE" not in str(caught.value)


def test_rejected_pdf_does_not_embed_or_persist_and_next_upload_works(settings, monkeypatch):
    with client_for(settings) as client:
        service = client.app.state.services.documents
        calls = []
        embed = service._embed_chunks

        def observed(*args):
            calls.append(True)
            return embed(*args)

        monkeypatch.setattr(service, "_embed_chunks", observed)
        for name, data, expected in (
            ("broken.pdf", b"%PDF-bad", 422),
            ("big.pdf", b"%PDF-" + b"x" * (10 * 1024 * 1024), 413),
        ):
            response = client.post("/api/documents", files={"file": (name, data, "application/pdf")})
            assert response.status_code == expected
        assert calls == []
        assert client.get("/api/documents").json()["documents"] == []
        assert not list(service.files_dir.rglob("*.pdf"))
        ok = client.post("/api/documents", files={"file": ("notes.txt", b"Still works", "text/plain")})
        assert ok.status_code == 201 and ok.json()["extraction"] is None


def test_legacy_pdf_coverage_is_unknown_until_reindex(settings):
    with client_for(settings) as client:
        service = client.app.state.services.documents
        doc = client.post("/api/documents", files={"file": ("notes.pdf", revision_notes(), "application/pdf")}).json()
        with service.store._conn() as conn:
            conn.execute("UPDATE rag_documents SET extraction=NULL WHERE id=?", (doc["id"],))
        assert client.get("/api/documents").json()["documents"][0]["extraction"] is None
        assert "coverage unknown" in service._inventory("default")
        assert client.post(f"/api/documents/{doc['id']}/reindex").json()["extraction"]["text_pages"] == 38


def test_automatic_workspace_migration_refreshes_coverage(settings):
    with client_for(settings) as client:
        service = client.app.state.services.documents
        doc = client.post("/api/documents", files={"file": ("notes.pdf", revision_notes(), "application/pdf")}).json()
        # Simulate a previous chunking version with no recorded coverage.
        with service.store._conn() as conn:
            conn.execute("UPDATE rag_documents SET index_version='previous', extraction=NULL WHERE id=?", (doc["id"],))
        service._ensure_workspace("default")
        stored = service.list_documents("default")[0]
        assert stored["index_version"] == service.index_version
        assert stored["extraction"]["text_pages"] == 38


def test_duplicate_skips_extraction_and_is_scoped(settings, monkeypatch):
    from app.rag import service

    with client_for(settings) as client:
        upload = lambda ws="default": client.post("/api/documents", data={"workspace_id": ws},
                                                 files={"file": ("notes.txt", b"Same notes", "text/plain")})
        first = upload().json()
        original = service.validate_and_extract
        calls = []

        def observed(*args, **kwargs):
            calls.append(True)
            return original(*args, **kwargs)

        monkeypatch.setattr(service, "validate_and_extract", observed)
        duplicate = upload()
        assert duplicate.status_code == 409 and calls == []
        assert duplicate.json()["error"]["document_id"] == first["id"]
        ws = client.post("/api/workspaces", json={"name": "Other"}).json()["id"]
        assert upload(ws).status_code == 201 and len(calls) == 1


def test_concurrent_duplicates_embed_once_and_leave_one_original(settings, monkeypatch):
    from app.rag import service

    barrier = threading.Barrier(2)
    extract = service.validate_and_extract

    def together(*args, **kwargs):
        result = extract(*args, **kwargs)
        barrier.wait(timeout=5)
        return result

    monkeypatch.setattr(service, "validate_and_extract", together)
    with client_for(settings) as client, ThreadPoolExecutor(max_workers=2) as pool:
        documents = client.app.state.services.documents
        embed = documents._embed_chunks
        calls = []

        def observed(*args):
            calls.append(True)
            return embed(*args)

        monkeypatch.setattr(documents, "_embed_chunks", observed)
        def upload():
            return client.post("/api/documents", files={"file": ("notes.txt", b"Concurrent notes", "text/plain")})

        responses = list(pool.map(lambda _: upload(), range(2)))
        assert sorted(response.status_code for response in responses) == [201, 409]
        success = next(response.json() for response in responses if response.status_code == 201)
        failure = next(response.json() for response in responses if response.status_code == 409)
        assert failure["error"]["document_id"] == success["id"]
        assert len(calls) == 1
        assert len(documents.store.list_documents("default")) == 1
        assert len(list(documents.files_dir.rglob("*.txt"))) == 1


def test_individual_upload_failure_preserves_success_and_retry(settings, monkeypatch):
    with client_for(settings) as client:
        documents = client.app.state.services.documents
        first = client.post("/api/documents", files={"file": ("first.txt", b"First notes", "text/plain")}).json()
        insert = documents.store.insert_document

        def fail(*args):
            raise OSError("injected storage failure")

        monkeypatch.setattr(documents.store, "insert_document", fail)
        with pytest.raises(OSError):
            client.post("/api/documents", files={"file": ("second.txt", b"Second notes", "text/plain")})
        assert [doc["id"] for doc in documents.store.list_documents("default")] == [first["id"]]
        assert len(list(documents.files_dir.rglob("*.txt"))) == 1
        monkeypatch.setattr(documents.store, "insert_document", insert)
        second = client.post("/api/documents", files={"file": ("second.txt", b"Second notes", "text/plain")})
        assert second.status_code == 201
    with client_for(settings) as client:
        assert len(client.get("/api/documents").json()["documents"]) == 2


def test_generated_resource_profile_is_bounded_and_reports_its_limits():
    from evals.experiments.phase3_ingestion import generated_pdf, profile
    from app.rag.structured import WordTokenizer

    for pages in (0, 301):
        with pytest.raises(ValueError):
            generated_pdf(pages)
    report = profile(WordTokenizer(), sizes=(1, 2), repetitions=1)
    assert len(report["workloads"]) == 2
    for row in report["workloads"]:
        run, = row["runs"]
        assert run["pages"] == row["pages"] and run["chunks"] >= row["pages"]
        assert run["input_bytes"] < 10 * 1024 * 1024 and run["characters"] > 0
        assert run["total_seconds"] >= run["extraction_seconds"] > 0
        assert run["chunking_seconds"] > 0 and row["python_peak_allocated_bytes"] > 0
    assert len(report["limitations"]) == 4


def test_approved_page_cap_is_checked_before_page_extraction(settings, monkeypatch):
    from app.rag import extract
    from app.rag import pdf_process

    entry = pdf_process._ENTRY
    monkeypatch.setattr(pdf_process, "_ENTRY", """
from app.rag import extract
from pypdf._page import PageObject
extract.MAX_PDF_PAGES = 39
def forbidden(*args, **kwargs):
    raise AssertionError('page extraction must not run before the page-count bound')
PageObject.extract_text = forbidden
""" + entry)

    monkeypatch.setattr(extract, "MAX_PDF_PAGES", 39)
    original = PageObject.extract_text
    calls = []

    def observed(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(PageObject, "extract_text", observed)
    with client_for(settings) as client:
        response = client.post("/api/documents", files={"file": ("notes.pdf", revision_notes(), "application/pdf")})
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "document_limit_exceeded" and calls == []
        assert client.get("/api/documents").json()["documents"] == []
        monkeypatch.setattr(extract, "MAX_PDF_PAGES", 40)
        monkeypatch.setattr(pdf_process, "_ENTRY",
                            "from app.rag import extract; extract.MAX_PDF_PAGES = 40\n" + entry)
        assert client.post("/api/documents",
                           files={"file": ("notes.pdf", revision_notes(), "application/pdf")}).status_code == 201


@pytest.mark.parametrize("extension", ["txt", "md"])
def test_text_character_cap_checks_exact_boundary(extension, monkeypatch):
    from app.rag import extract

    monkeypatch.setattr(extract, "MAX_EXTRACTED_CHARACTERS", 7)
    assert validate_and_extract(f"notes.{extension}", b"1234567").sections[0].text == "1234567"
    with pytest.raises(DocumentError) as caught:
        validate_and_extract(f"notes.{extension}", b"12345678")
    assert caught.value.status_code == 413 and caught.value.code == "document_limit_exceeded"


def test_pdf_character_cap_is_cumulative_not_per_page(monkeypatch):
    from app.rag import extract

    data = revision_notes()
    total = sum(len(section.text) for section in _extract_pdf(data).sections)
    monkeypatch.setattr(extract, "MAX_EXTRACTED_CHARACTERS", total)
    assert len(_extract_pdf(data).sections) == 38
    monkeypatch.setattr(extract, "MAX_EXTRACTED_CHARACTERS", total - 1)
    with pytest.raises(DocumentError) as caught:
        _extract_pdf(data)
    assert caught.value.status_code == 413 and caught.value.code == "document_limit_exceeded"


@pytest.mark.parametrize("chunker", ["legacy", "structured"])
def test_chunk_cap_rejects_before_embedding_and_next_upload_works(settings, monkeypatch, chunker):
    from app.rag import service, structured

    monkeypatch.setattr(service, "MAX_DOCUMENT_CHUNKS", 1)
    monkeypatch.setattr(structured, "MAX_DOCUMENT_CHUNKS", 1)
    settings.provider = "demo"
    app = create_app(settings, callbacks=[], rag_settings=RagSettings(
        _env_file=None, CHOTU_EMBEDDER="hash", CHOTU_CHUNKER=chunker, CHOTU_RETRIEVAL_STRATEGY="dense"))
    with TestClient(app, base_url="http://localhost") as client:
        documents = app.state.services.documents
        embed = documents.embedder.embed_documents

        def forbidden(*args):
            pytest.fail("over-limit input must not embed")

        monkeypatch.setattr(documents.embedder, "embed_documents", forbidden)
        response = client.post("/api/documents", files={"file": ("notes.txt", b"tree " * 400, "text/plain")})
        assert response.status_code == 413 and response.json()["error"]["code"] == "document_limit_exceeded"
        assert documents.list_documents("default") == [] and not list(documents.files_dir.rglob("*.txt"))
        monkeypatch.setattr(documents.embedder, "embed_documents", embed)
        assert client.post("/api/documents",
                           files={"file": ("small.txt", b"tree", "text/plain")}).status_code == 201


def test_ingestion_caps_match_owner_approved_values():
    from app.rag.config import MAX_DOCUMENT_CHUNKS, MAX_EXTRACTED_CHARACTERS, MAX_FILE_BYTES, MAX_PDF_PAGES

    assert (MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_EXTRACTED_CHARACTERS, MAX_DOCUMENT_CHUNKS) == (
        10 * 1024 * 1024, 300, 2_000_000, 5_000)
