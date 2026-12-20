"""Synthetic runner/storage plumbing only. Never imports the dataset runners."""
import numpy as np
import pytest

from evals.phase3_smoke import run


def test_synthetic_smoke_keeps_quality_pending_and_reports_disabled_reranker(tmp_path):
    report = run(tmp_path, repeats=1)
    assert report["held_out_dataset"] == "NOT ACCESSED"
    assert report["quality_acceptance"] == "PENDING"
    assert len(report["strategies"]) == 6
    reranked = report["strategies"][-1]
    assert reranked["strategy"] == "hybrid_rerank"
    assert reranked["results"][0]["diagnostics"]["fallback"] == "reranker_unavailable"
    assert reranked["results"][-1]["hits"] == []
    assert report["strategies"][0]["results"][-1]["overview"] is True


def test_qdrant_local_and_faiss_use_identical_synthetic_vectors(tmp_path):
    pytest.importorskip("qdrant_client")
    from evals.experiments.phase3_storage import compare_storage
    vectors = np.random.default_rng(13).normal(size=(8, 16)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    report = compare_storage(tmp_path, vectors, vectors[:3], 3, sqlite_bytes=12345)
    assert all(row["same_top_k_set"] for row in report["queries"])
    assert report["faiss_plus_sqlite_bytes"] == report["faiss_index_bytes"] + 12345
    assert report["qdrant_plus_sqlite_bytes"] == report["qdrant_bytes"] + 12345
