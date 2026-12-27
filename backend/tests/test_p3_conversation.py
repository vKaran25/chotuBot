"""Synthetic multi-turn reproduction. No owner files, answer provider or benchmark."""
import os
from io import BytesIO
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.config import REPO_ROOT, Settings
from app.main import create_app
from app.rag.answer import NO_EVIDENCE_REPLY
from app.rag.config import RagSettings


def revision_notes(repetitions=1):
    writer = PdfWriter()
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    topics = {
        1: "DSA revision notes: sorting, AVL trees and graphs.",
        17: "AVL trees maintain balance using single and double rotations.",
        38: "AVL deletion may require rebalancing several ancestors.",
    }
    for number in range(1, 41):
        page = writer.add_blank_page(width=612, height=792)
        if number in (9, 24):
            continue
        text = (topics.get(number, f"Graph exercise {number}: trace the breadth first traversal.") + " ") * repetitions
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 36 700 Td ({text}) Tj ET".encode("ascii"))
        page.replace_contents(stream)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def test_p3_synthetic_pdf_coverage():
    from app.rag.extract import validate_and_extract

    doc = validate_and_extract("notes.pdf", revision_notes(), structure_aware=True)
    pages = {section.location["page"]: section.text for section in doc.sections}
    assert doc.page_count == 40
    assert set(pages) == set(range(1, 41)) - {9, 24}
    assert "AVL trees" in pages[17] and "AVL deletion" in pages[38]


@pytest.mark.skipif(os.getenv("CHOTU_P3_LOCAL_MODELS") != "1" or os.getenv("HF_HUB_OFFLINE") != "1",
                    reason="opt-in: offline cached embedding and reranking models")
def test_p3_b01_conversation_probe(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, CHOTU_PROVIDER="demo", CHOTU_DB_PATH=tmp_path / "test.db",
                        CHOTU_LANGSMITH_ENABLED=False, NVIDIA_API_KEY="", LANGSMITH_API_KEY="")
    rag = RagSettings(_env_file=None, CHOTU_EMBEDDER="fastembed", CHOTU_CHUNKER="structured",
                      CHOTU_RETRIEVAL_STRATEGY="hybrid_rerank", CHOTU_RAG_DIR=tmp_path / "rag",
                      CHOTU_MODELS_CACHE=REPO_ROOT / ".p3-work/models")
    app = create_app(settings, rag_settings=rag, callbacks=[])
    reranker = app.state.services.documents.reranker
    score = reranker.score
    observed = []

    def record_scores(query, hits):
        scores = score(query, hits)
        observed.extend((h.location["page"], round(s, 3)) for h, s in zip(hits, scores))
        return scores

    monkeypatch.setattr(reranker, "score", record_scores)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        def ask(label, message, session=None, attached=True):
            observed.clear()
            result = client.post("/api/chat", json={
                "message": message, "session_id": session, "use_documents": attached,
            })
            assert result.status_code == 200
            body = result.json()
            assert session is None or body["session_id"] == session
            pages = [c["location"]["page"] for c in body.get("citations", [])]
            refused = body["message"]["content"] == NO_EVIDENCE_REPLY
            print(label, "fixed refusal" if refused else "response", "pages", pages,
                  "reranked", len(observed), "best", max(observed, key=lambda x: x[1], default=None),
                  "losses", (client.app.state.chat_diagnostics[-1]["retrieval"] or {}).get("losses", {}))
            if label == "inventory":
                assert "notes.pdf" in body["message"]["content"] and "40 pages" in body["message"]["content"]
            if label == "follow-up":
                assert client.app.state.chat_diagnostics[-1]["route"] == "clarify" or pages
            if label in {"greeting", "repeat", "inventory"}:
                assert not refused and not pages
                assert client.app.state.chat_diagnostics[-1]["retrieval"] is None
            return body

        start = ask("plain", "hi", attached=False)
        assert start["message"]["content"] != NO_EVIDENCE_REPLY
        sid = start["session_id"]
        pdf = revision_notes()
        before = perf_counter()
        uploaded = client.post("/api/documents", files={"file": ("notes.pdf", pdf, "application/pdf")})
        assert uploaded.status_code == 201
        assert uploaded.json()["page_count"] == 40
        print("upload seconds", round(perf_counter() - before, 2), "chunks", uploaded.json()["chunk_count"])
        question = "is there no avl trees stuff in there"
        for label, text in [
            ("intro", "these are my dsa revision notes i will be asking question from it do you think you can answer ???"),
            ("coverage", "tell what theory about avl trees is missing in this"),
            ("topic", question),
            ("follow-up", "What about deletion?"),
            ("inventory", "is there any doc in memory"),
            ("greeting", "hi"),
            ("repeat", "hi"),
        ]:
            ask(label, text, sid)
        assert client.get(f"/api/sessions/{sid}").json()["message_count"] == 16
        ask("reopened", question, sid)
        ask("standalone", question)
        direct = ask("direct", "How do AVL trees maintain balance?")
        assert 17 in [c["location"]["page"] for c in direct["citations"]]
        assert any(page == 17 for page, _ in observed)
        topic = ask("explicit-topic", "Explain AVL trees")
        assert topic["citations"]
        resolved = ask("resolved", "What about deletion?", topic["session_id"])
        assert client.app.state.chat_diagnostics[-1]["retrieval"]["followup"]
        assert 38 in [c["location"]["page"] for c in resolved["citations"]]
