"""One exact FAISS index per workspace (P2-REQ-6). SQLite holds the vectors; these files are a rebuildable cache."""
from __future__ import annotations

import json
import hashlib
import logging
import os
import threading
from pathlib import Path

import faiss
import numpy as np

from app.rag.config import INDEX_VERSION

log = logging.getLogger(__name__)


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class IndexManager:
    """`IndexFlatIP` over L2-normalised vectors = exact cosine search. Thread-safe."""

    def __init__(self, root: Path, dim: int, embedder_name: str, version: str = INDEX_VERSION):
        self.root, self.dim, self.embedder_name = Path(root), dim, embedder_name
        self.version = version
        self._cache: dict[str, tuple[faiss.Index, list[str], str | None]] = {}
        self._lock = threading.RLock()

    def _dir(self, ws: str) -> Path:
        return self.root / ws

    def _remember(self, ws, entry):
        # The caller holds _lock; dict insertion order supplies a four-workspace LRU.
        self._cache.pop(ws, None)
        self._cache[ws] = entry
        while len(self._cache) > 4:
            self._cache.pop(next(iter(self._cache)))

    def set_version(self, version: str) -> None:
        with self._lock:
            if self.version != version:
                self.version = version
                self._cache.clear()

    def rebuild(self, ws: str, ids: list[str], vectors: np.ndarray, generation: str | None = None) -> None:
        vectors = np.ascontiguousarray(vectors, dtype=np.float32).reshape(-1, self.dim)
        if len(ids) != len(vectors):
            raise ValueError("ids and vectors differ in length")
        if len(set(ids)) != len(ids) or not all(isinstance(cid, str) for cid in ids):
            raise ValueError("chunk ids must be unique strings")
        if not np.isfinite(vectors).all():
            raise ValueError("vectors must contain finite values")
        index = faiss.IndexFlatIP(self.dim)
        if len(ids):
            index.add(vectors)
        with self._lock:
            d = self._dir(ws)
            d.mkdir(parents=True, exist_ok=True)
            # serialize_index + Python I/O instead of faiss.write_index: works with non-ASCII Windows paths.
            data = faiss.serialize_index(index).tobytes()
            _atomic_write(d / "index.faiss", data)
            meta = {"index_version": self.version, "embedder": self.embedder_name, "dim": self.dim, "ids": ids,
                    "generation": generation, "checksum": hashlib.sha256(data).hexdigest(),
                    "ids_checksum": hashlib.sha256(json.dumps(ids).encode()).hexdigest()}
            _atomic_write(d / "ids.json", json.dumps(meta).encode())
            self._remember(ws, (index, list(ids), generation))

    def _load(self, ws: str, generation: str | None = None) -> tuple[faiss.Index, list[str], str | None] | None:
        d = self._dir(ws)
        try:
            meta = json.loads((d / "ids.json").read_text(encoding="utf-8"))
            if (meta.get("index_version"), meta.get("embedder"), meta.get("dim")) != (
                self.version, self.embedder_name, self.dim
            ):
                return None
            if generation is not None and meta.get("generation") != generation:
                return None
            data = (d / "index.faiss").read_bytes()
            if hashlib.sha256(data).hexdigest() != meta.get("checksum"):
                return None
            ids = meta["ids"]
            if (not isinstance(ids, list) or not all(isinstance(cid, str) for cid in ids)
                    or len(set(ids)) != len(ids)
                    or hashlib.sha256(json.dumps(ids).encode()).hexdigest() != meta.get("ids_checksum")):
                return None
            index = faiss.deserialize_index(np.frombuffer(data, dtype=np.uint8))
            if index.ntotal != len(ids) or index.d != self.dim:
                return None
            return index, ids, meta.get("generation")
        except Exception:  # missing or corrupt cache files -> caller rebuilds from SQLite
            return None

    def search(self, ws: str, query: np.ndarray, k: int, generation: str | None = None) -> list[tuple[str, float]] | None:
        """Top-k (chunk_id, cosine) for one workspace, or None when no usable index exists yet."""
        with self._lock:
            entry = self._cache.get(ws)
            if entry is not None and generation is not None and entry[2] != generation:
                entry = None
            if entry is None:
                entry = self._load(ws, generation)
                if entry is None:
                    return None
            self._remember(ws, entry)
        index, ids, _ = entry
        if not ids or k <= 0:
            return []
        q = np.ascontiguousarray(query, dtype=np.float32).reshape(1, self.dim)
        scores, rows = index.search(q, min(k, len(ids)))
        return [(ids[r], float(s)) for s, r in zip(scores[0], rows[0]) if r >= 0]

    def drop(self, ws: str) -> None:
        with self._lock:
            self._cache.pop(ws, None)
