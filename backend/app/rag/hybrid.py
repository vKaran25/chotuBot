"""Local lexical retrieval and deterministic fusion. Score types intentionally remain distinct."""
from __future__ import annotations

import logging
import math
import re
import sqlite3
from contextvars import ContextVar
from dataclasses import replace
from time import perf_counter

from app.rag.retriever import Hit
from app.rag.errors import DocumentError
from app.rag.rerank import RerankerMalformedOutput
from app.rag.support import score_support

log = logging.getLogger(__name__)


class LexicalRetriever:
    min_score = 0.0

    def __init__(self, store, embedder_name):
        self.store, self.embedder_name = store, embedder_name
        self._diagnostics = ContextVar(f"lexical-diagnostics-{id(self)}", default=None)

    def diagnostics(self) -> dict:
        return self._diagnostics.get() or {}

    def retrieve(self, workspace_id: str, query: str, k: int, *,
                 document_ids: frozenset[str] | None = None) -> list[Hit]:
        self._diagnostics.set(None)
        scope = {"document_ids": document_ids} if document_ids is not None else {}
        try:
            found = self.store.lexical_search(workspace_id, query, k, self.embedder_name, **scope)
        except sqlite3.DatabaseError:
            try:
                self.store.rebuild_lexical()
                found = self.store.lexical_search(workspace_id, query, k, self.embedder_name, **scope)
            except sqlite3.DatabaseError:
                raise DocumentError(503, "lexical_unavailable", "The local lexical index could not be rebuilt.") from None
        rows = self.store.get_chunks([cid for cid, _ in found])
        hits = []
        for cid, score in found:
            row = rows.get(cid)
            if (row is not None and row["workspace_id"] == workspace_id
                    and row["index_version"] == self.store.index_version and row["embedder"] == self.embedder_name
                    and (document_ids is None or row["document_id"] in document_ids)):
                hits.append(Hit(cid, row["document_id"], row["filename"], row["text"], row["location"], score,
                                row["context"], {"bm25": score}, {"lexical": len(hits) + 1}))
        valid_ids = {h.chunk_id for h in hits}
        self._diagnostics.set({"counts": {"found": len(found), "source_valid": len(hits)},
                               "rejected": [{"chunk_id": cid, "reason": "source_invalid"}
                                            for cid, _ in found if cid not in valid_ids]})
        return hits


def fuse(dense: list[Hit], lexical: list[Hit], method="rrf", constant=60, dense_weight=0.5) -> list[Hit]:
    if method not in {"rrf", "weighted"} or constant < 1 or not 0 <= dense_weight <= 1:
        raise ValueError("invalid fusion configuration")
    combined: dict[str, Hit] = {}
    totals: dict[str, float] = {}
    for name, channel, weight in (("dense", dense, dense_weight), ("lexical", lexical, 1 - dense_weight)):
        # Duplicates count once per channel, never as additional votes.
        first_hits = {}
        for hit in channel:
            first_hits.setdefault(hit.chunk_id, hit)
        unique = list(first_hits.values())
        valid = [h for h in unique if math.isfinite(h.score)]
        lo = min((h.score for h in valid), default=0)
        hi = max((h.score for h in valid), default=0)
        for rank, hit in enumerate(valid, 1):
            old = combined.get(hit.chunk_id, hit)
            combined[hit.chunk_id] = replace(old, scores={**old.scores, **hit.scores},
                                              ranks={**old.ranks, **hit.ranks, name: rank})
            contribution = 1 / (constant + rank) if method == "rrf" else (
                weight * ((hit.score - lo) / (hi - lo) if hi > lo else 1.0))
            totals[hit.chunk_id] = totals.get(hit.chunk_id, 0) + contribution
    ordered = sorted(combined, key=lambda cid: (-totals[cid], cid))
    return [replace(combined[cid], score=totals[cid],
                    scores={**combined[cid].scores, method: totals[cid]},
                    ranks={**combined[cid].ranks, "fusion": rank}) for rank, cid in enumerate(ordered, 1)]


class HybridRetriever:
    min_score = float("-inf")  # eligibility below uses typed scores, never the old cosine cutoff on fusion scores

    def __init__(self, dense, lexical, settings, reranker=None):
        self.dense, self.lexical, self.settings, self.reranker = dense, lexical, settings, reranker
        self._diagnostics = ContextVar(f"rag-diagnostics-{id(self)}", default=None)

    def diagnostics(self) -> dict:
        return self._diagnostics.get() or {}

    def retrieve(self, workspace_id: str, query: str, k: int, *,
                 document_ids: frozenset[str] | None = None) -> list[Hit]:
        self._diagnostics.set(None)
        timing = {}
        counts = {"reranked": 0}
        rejected = []
        scope = {"document_ids": document_ids} if document_ids is not None else {}
        candidate_stages = {}

        def snapshot(name, hits, depth):
            candidate_stages[name] = {
                "requested_depth": depth,
                "hits": [{"chunk_id": h.chunk_id, "document_id": h.document_id,
                          "scores": dict(h.scores), "ranks": dict(h.ranks)} for h in hits],
            }

        def reject(hit, reason):
            rejected.append({"chunk_id": hit.chunk_id, "reason": reason,
                             "scores": hit.scores, "ranks": hit.ranks})

        started = perf_counter()
        dense = self.dense.retrieve(workspace_id, query, self.settings.candidate_k, **scope)
        snapshot("dense", dense, self.settings.candidate_k)
        timing["dense_seconds"] = perf_counter() - started
        timing.update(self.dense.diagnostics().get("stages", {}))
        started = perf_counter()
        lexical = self.lexical.retrieve(workspace_id, query, self.settings.candidate_k, **scope)
        snapshot("lexical", lexical, self.settings.candidate_k)
        timing["lexical_seconds"] = perf_counter() - started
        started = perf_counter()
        candidates = fuse(dense, lexical, self.settings.fusion, self.settings.rrf_constant, self.settings.dense_weight)
        snapshot("fused", candidates, self.settings.candidate_k * 2)
        counts.update(dense=len(dense), lexical=len(lexical), fused=len(candidates))
        channels = {"dense": self.dense.diagnostics(), "lexical": self.lexical.diagnostics()}
        # Provisional evidence gate: exact-term evidence OR the legacy dense evidence threshold.
        # Later held-out calibration may replace this; a fusion score is not a relevance probability.
        eligible = []
        for h in candidates:
            if h.scores.get("bm25", 0) > 0 or h.scores.get("cosine", -1) >= self.dense.min_score:
                eligible.append(h)
            else:
                reject(h, "evidence_gate")
        counts["eligible"] = len(eligible)
        snapshot("eligible", eligible, self.settings.candidate_k * 2)
        for h in eligible[self.settings.candidate_k:]:
            reject(h, "candidate_limit")
        candidates = eligible[:self.settings.candidate_k]
        counts["rerank_input"] = len(candidates) if self.reranker is not None else 0
        timing["fusion_seconds"] = perf_counter() - started
        fallback = None
        if candidates and self.reranker is not None:
            started = perf_counter()
            try:
                scores = self.reranker.score(query, candidates)
                try:
                    if len(scores) != len(candidates) or any(
                            isinstance(s, (bool, str)) or not math.isfinite(s) for s in scores):
                        raise ValueError
                except (TypeError, ValueError, OverflowError):
                    raise RerankerMalformedOutput("invalid reranker scores") from None
                candidates = sorted(
                    (replace(h, score=float(score), scores={**h.scores, "reranker_logit": float(score)})
                     for h, score in zip(candidates, scores)), key=lambda h: (-h.score, h.chunk_id))
                candidates = [replace(h, ranks={**h.ranks, "reranker": i})
                              for i, h in enumerate(candidates, 1)]
                counts["reranked"] = len(candidates)
                snapshot("reranked_before_cutoff", candidates, self.settings.candidate_k)
                if self.settings.support_policy == "windows":
                    support, missing, count = score_support(
                        query, candidates, self.dense.store, workspace_id, self.dense.embedder.name, self.reranker)
                    counts["support_windows"] = count
                    candidates = [replace(h, scores={**h.scores, "support_window_logit": support[h.chunk_id]})
                                  if h.chunk_id in support else h for h in candidates]
                    snapshot("support_checked", candidates, self.settings.candidate_k)
                    for h in candidates:
                        if h.chunk_id in missing:
                            reject(h, "topic_terms_missing")
                        elif h.scores.get("support_window_logit", float("-inf")) < self.settings.rerank_min_score:
                            reject(h, "support_window_cutoff")
                    candidates = [h for h in candidates if h.chunk_id not in missing and
                                  h.scores.get("support_window_logit", float("-inf")) >= self.settings.rerank_min_score]
                else:
                    for h in candidates:
                        if h.score < self.settings.rerank_min_score:
                            reject(h, "reranker_cutoff")
                    candidates = [h for h in candidates if h.score >= self.settings.rerank_min_score]
            except Exception as exc:
                # Never log exception messages: model failures can contain document text.
                fallback = getattr(exc, "code", None) or (
                    "reranker_timeout" if isinstance(exc, TimeoutError) else "reranker_unavailable")
                if self.settings.support_policy == "windows":
                    log.warning("%s; window support unavailable", fallback)
                    raise DocumentError(503, "support_unavailable", "The local evidence check is unavailable. "
                                        "No unchecked fallback answer was generated.") from None
                log.warning("%s; using hybrid retrieval", fallback)
            timing["rerank_seconds"] = perf_counter() - started
        counts["accepted"] = len(candidates)
        snapshot("accepted", candidates, self.settings.candidate_k)
        rows = self.dense.store.get_chunks([h.chunk_id for h in candidates])
        valid = []
        for h in candidates:
            row = rows.get(h.chunk_id)
            if (row is None or row["workspace_id"] != workspace_id
                    or row["index_version"] != self.dense.store.index_version
                    or row["embedder"] != self.dense.embedder.name
                    or document_ids is not None and row["document_id"] not in document_ids):
                reject(h, "source_invalid")
            else:
                valid.append(h)
        candidates = valid
        counts["source_valid"] = len(candidates)
        hits, seen = [], set()
        for h in candidates:
            # Only identical text within a source is redundant; distinct values and
            # cross-file attribution must remain available for comparisons.
            key = (h.document_id, h.context,
                   " ".join(re.sub(r"(?<=\w)-\n(?=\w)", "", h.text).split()))
            if key in seen:
                reject(h, "duplicate_passage")
            elif len(hits) >= max(0, k):
                reject(h, "delivery_limit")
            else:
                seen.add(key)
                hits.append(h)
        counts["delivered"] = len(hits)
        snapshot("delivered", hits, max(0, k))
        self._diagnostics.set({"strategy": self.settings.retrieval_strategy, "fusion": self.settings.fusion,
                               "support_policy": self.settings.support_policy,
                               "index_version": self.dense.store.index_version, "fallback": fallback,
                               "stages": timing, "counts": counts, "rejected": rejected,
                                "channels": channels,
                                "candidate_stages": candidate_stages,
                               "dense_count": len(dense), "lexical_count": len(lexical),
                               "hits": [{"chunk_id": h.chunk_id, "document_id": h.document_id,
                                         "scores": h.scores, "ranks": h.ranks} for h in hits]})
        return hits
