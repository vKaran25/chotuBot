"""Opt-in checks on unrelated generated text; never a golden dataset evaluation."""
import os

import pytest

from app.config import REPO_ROOT
from app.rag.embeddings import FastEmbedEmbedder
from app.rag.extract import validate_and_extract
from app.rag.rerank import LocalReranker
from app.rag.retriever import Hit
from app.rag.structured import structured_chunks


@pytest.mark.skipif(os.environ.get("CHOTU_P3_LOCAL_MODELS") != "1",
                    reason="opt-in: cached local models and synthetic text only")
def test_P3_REQ04_REQ09_real_token_limits_and_cpu_reranker():
    embedder = FastEmbedEmbedder(REPO_ROOT / ".p3-work/models")
    tokenizer = embedder.tokenizer()
    source = "# Network configuration\n\n" + "\n\n".join(
        f"Paragraph {i}: ERR_AUTH_42 means the session expired. Reset the local switch to reconnect. "
        "Connection retries must respect the configured backoff window." for i in range(80))
    extracted = validate_and_extract("generated.md", source.encode(), structure_aware=True)
    chunks = structured_chunks("generated", extracted, tokenizer, "synthetic-real-token-test", 256, 32)
    assert len(chunks) > 5
    assert all(len(tokenizer.spans(c.embedding_text)) <= 256 for c in chunks)
    assert all(c.text == extracted.sections[0].text[c.start:c.end] for c in chunks)
    hits = [Hit(c.id, "generated", "generated.md", c.text, c.location, 0, c.context) for c in chunks[:3]]
    reranker = LocalReranker(REPO_ROOT / ".p3-work/models", "Xenova/ms-marco-MiniLM-L-6-v2", timeout=60)
    try:
        scores = reranker.score("How do I reset ERR_AUTH_42?", hits)
        assert len(scores) == len(hits) and max(scores) > 0
    finally:
        reranker.close()


@pytest.mark.skipif(os.getenv("CHOTU_P3_LOCAL_MODELS") != "1" or os.getenv("HF_HUB_OFFLINE") != "1",
                    reason="opt-in: offline cached tokenizer only")
def test_p3_d01_cached_tokenizer_source_invariants():
    from tests.test_p3_chunking import check_source_invariants, edge_documents

    tokenizer = FastEmbedEmbedder(REPO_ROOT / ".p3-work/models").tokenizer()
    for doc in edge_documents():
        check_source_invariants(doc, tokenizer)
