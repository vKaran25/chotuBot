"""Scoped retrieval behind one small interface (P2-REQ-6, P2-REQ-9).

Phase 3 extension point: add other `Retriever` implementations (BM25, hybrid, reranking) and choose one in
`DocumentService`; chat wiring only depends on this protocol and `Hit`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from contextvars import ContextVar
from time import perf_counter
from typing import Any, Callable, Protocol
import numpy as np

from app.rag.embeddings import Embedder
from app.rag.index import IndexManager
from app.rag.errors import DocumentError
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


@dataclass(frozen=True)
class SearchRequest:
    workspace_id: str
    query: str
    limit: int = 5
    document_ids: frozenset[str] | None = None

    def __post_init__(self):
        if not isinstance(self.query, str) or not self.query.strip() or len(self.query) > 8000:
            raise ValueError("search requires 1–8000 query characters")
        if isinstance(self.limit, bool) or not isinstance(self.limit, int) or not 1 <= self.limit <= 100:
            raise ValueError("search limit must be between 1 and 100")
        if self.document_ids is not None and (
                not isinstance(self.document_ids, frozenset)
                or not all(isinstance(cid, str) for cid in self.document_ids)):
            raise ValueError("document scope must be a frozenset of document ids")


@dataclass(frozen=True)
class Evidence:
    """Ranked candidates, not a claim that they support an answer."""
    workspace_id: str
    generation: str
    hits: tuple[Hit, ...]


class Retriever(Protocol):
    min_score: float

    def retrieve(self, workspace_id: str, query: str, k: int, *,
                 document_ids: frozenset[str] | None = None) -> list[Hit]:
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

    def retrieve(self, workspace_id: str, query: str, k: int, *,
                 document_ids: frozenset[str] | None = None) -> list[Hit]:
        self._diagnostics.set(None)
        if document_ids == frozenset():
            return []
        started = perf_counter()
        q = self.embedder.embed_query(query)
        try:
            q = np.asarray(q, dtype=np.float32)
            if q.shape != (self.embedder.dim,) or not np.isfinite(q).all():
                raise ValueError
        except (TypeError, ValueError):
            raise DocumentError(503, "embedding_unavailable", "The local embedding model returned an invalid query vector.") from None
        embedding_seconds = perf_counter() - started
        started = perf_counter()
        generation = self.store.generation(workspace_id)
        if document_ids is not None:
            # Restrict before ranking; post-filtering global top-k can lose every scoped hit.
            ids, vectors = self.store.workspace_vectors(
                workspace_id, self.embedder.name, self.embedder.dim, document_ids=document_ids)
            scored = zip(ids, (vectors @ np.asarray(q)).tolist())
            found = sorted(scored, key=lambda pair: (-pair[1], pair[0]))[:max(0, k)]
        else:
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
                    or row["index_version"] != self.store.index_version or row["embedder"] != self.embedder.name
                    or document_ids is not None and row["document_id"] not in document_ids):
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
