"""Same-vector synthetic storage comparison. No server or held-out corpus access."""
from pathlib import Path
from time import perf_counter
from importlib.metadata import version

import numpy as np

from app.rag.index import IndexManager


def disk_bytes(path):
    return sum(p.stat().st_size for p in Path(path).rglob("*") if p.is_file())


def compare_storage(path, vectors, queries, k=5, sqlite_bytes=0):
    from qdrant_client import QdrantClient, models
    root = Path(path)
    ids = list(range(len(vectors)))
    vectors = np.asarray(vectors, dtype=np.float32)
    faiss = IndexManager(root / "faiss", vectors.shape[1], "synthetic-fixed-vectors")
    started = perf_counter()
    faiss.rebuild("comparison", [str(i) for i in ids], vectors)
    faiss_build = perf_counter() - started
    client = QdrantClient(path=str(root / "qdrant"))
    try:
        started = perf_counter()
        client.create_collection("comparison", vectors_config=models.VectorParams(
            size=vectors.shape[1], distance=models.Distance.COSINE))
        client.upload_collection("comparison", vectors=vectors, ids=ids, wait=True)
        qdrant_build = perf_counter() - started
        results = []
        for query in queries:
            started = perf_counter()
            left = faiss.search("comparison", np.asarray(query, dtype=np.float32), k)
            faiss_seconds = perf_counter() - started
            started = perf_counter()
            right = client.query_points("comparison", query=np.asarray(query).tolist(), limit=k,
                                         with_payload=False).points
            qdrant_seconds = perf_counter() - started
            results.append({"faiss_ids": [int(cid) for cid, _ in left], "qdrant_ids": [p.id for p in right],
                            "faiss_scores": [score for _, score in left], "qdrant_scores": [p.score for p in right],
                            "same_top_k_set": {int(cid) for cid, _ in left} == {p.id for p in right},
                            "faiss_seconds": faiss_seconds, "qdrant_seconds": qdrant_seconds})
    finally:
        client.close()
    faiss_bytes, qdrant_bytes = disk_bytes(root / "faiss"), disk_bytes(root / "qdrant")
    return {"scope": "synthetic same-vector implementation check, not corpus quality evaluation",
            "qdrant_client_version": version("qdrant-client"), "vector_count": len(vectors),
            "dimensions": vectors.shape[1],
            "faiss_build_seconds": faiss_build, "qdrant_build_seconds": qdrant_build,
            "faiss_index_bytes": faiss_bytes, "qdrant_bytes": qdrant_bytes,
            "shared_sqlite_bytes": sqlite_bytes, "faiss_plus_sqlite_bytes": faiss_bytes + sqlite_bytes,
            "qdrant_plus_sqlite_bytes": qdrant_bytes + sqlite_bytes,
            "memory_comparison": None, "memory_reason": "not isolated; both candidates run in one process",
            "note": "Both candidates retain the same authoritative SQLite data; Qdrant is an index cache here.",
            "queries": results}
