"""Scoped retrieval behind one small interface (P2-REQ-6, P2-REQ-9).

Phase 3 extension point: add other `Retriever` implementations (BM25, hybrid, reranking) and choose one in
`DocumentService`; chat wiring only depends on this protocol and `Hit`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from contextvars import ContextVar
from time import perf_counter
from typing import Any, Callable, Protocol

from app.rag.embeddings import Embedder
from app.rag.index import IndexManager
from app.storage.documents import DocumentStore


@dataclass(frozen=True)
class Hit:
    chunk_id: str
    document_id: str
    filename: str
    text: str
    location: dict[str, Any]
    score: float
    context: str = ""
    scores: dict[str, float] = field(default_factory=dict)
    ranks: dict[str, int] = field(default_factory=dict)

    @property
    def retrieval_text(self) -> str:
        return f"{self.context}\n{self.text}" if self.context else self.text


class Retriever(Protocol):
    min_score: float

    def retrieve(self, workspace_id: str, query: str, k: int) -> list[Hit]:
        """Best-first hits from `workspace_id` only. May include weak hits; callers apply `min_score`."""
        ...


class FaissRetriever:
    def __init__(self, store: DocumentStore, indexes: IndexManager, embedder: Embedder,
                 rebuild: Callable[[str], None]):
        self.store, self.indexes, self.embedder, self._rebuild = store, indexes, embedder, rebuild
        self.min_score = embedder.min_score
        self._diagnostics = ContextVar(f"dense-diagnostics-{id(self)}", default=None)

    def diagnostics(self) -> dict:
        return self._diagnostics.get() or {}

    def retrieve(self, workspace_id: str, query: str, k: int) -> list[Hit]:
        self._diagnostics.set(None)
        started = perf_counter()
        q = self.embedder.embed_query(query)
        embedding_seconds = perf_counter() - started
        started = perf_counter()
        generation = self.store.generation(workspace_id)
        found = self.indexes.search(workspace_id, q, k, generation)
        if found is None:  # no cache file yet (or stale): rebuild from SQLite once
            self._rebuild(workspace_id)
            found = self.indexes.search(workspace_id, q, k, self.store.generation(workspace_id)) or []
        index_seconds = perf_counter() - started
        started = perf_counter()
        rows = self.store.get_chunks([cid for cid, _ in found])
        hits = []
        for cid, score in found:
            row = rows.get(cid)
            if (row is None or row["workspace_id"] != workspace_id
                    or row["index_version"] != self.store.index_version or row["embedder"] != self.embedder.name):
                continue
            hits.append(Hit(cid, row["document_id"], row["filename"], row["text"], row["location"], score,
                            row.get("context", ""), {"cosine": score}, {"dense": len(hits) + 1}))
        valid_ids = {h.chunk_id for h in hits}
        self._diagnostics.set({"stages": {"query_embedding_seconds": embedding_seconds,
                                          "dense_index_seconds": index_seconds,
                                          "dense_source_load_seconds": perf_counter() - started},
                               "counts": {"found": len(found), "source_valid": len(hits)},
                               "rejected": [{"chunk_id": cid, "reason": "source_invalid"}
                                            for cid, _ in found if cid not in valid_ids]})
        return hits
