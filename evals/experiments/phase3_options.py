"""Candidate checks using only fixed synthetic text supplied by the synthetic smoke command."""
import re
from time import perf_counter

import numpy as np

from app.rag.embeddings import FastEmbedEmbedder, STOPWORDS
from app.rag.rerank import LocalReranker
from app.rag.retriever import Hit


def compare_options(service, documents, queries, *, real_models=False):
    report = {}
    lexical = service.retriever.lexical
    started = perf_counter()
    fts = [[{"filename": h.filename, "score": h.score} for h in lexical.retrieve("default", q, 5)] for q in queries]
    report["fts5"] = {"seconds": perf_counter() - started, "results": fts,
                      "lifecycle": "transactional SQLite triggers; source rows enforce workspace/version ownership"}
    try:
        from rank_bm25 import BM25Okapi
        tokenize = lambda value: [t for t in re.findall(r"\w+", value.casefold()) if t not in STOPWORDS]
        names = list(documents)
        started = perf_counter()
        bm25 = BM25Okapi([tokenize(documents[name]) for name in names])
        build = perf_counter() - started
        started = perf_counter()
        results = [[{"filename": names[i], "score": float(scores[i])} for i in
                    sorted(range(len(names)), key=lambda i: (-scores[i], names[i]))]
                   for scores in (bm25.get_scores(tokenize(q)) for q in queries)]
        report["rank_bm25"] = {"build_seconds": build, "query_seconds": perf_counter() - started,
                               "results": results, "lifecycle": "in-memory snapshot; manual rebuild/update/delete required"}
    except ImportError:
        report["rank_bm25"] = {"status": "NOT INSTALLED", "reason": "optional candidate dependency"}
    report["lexical_decision"] = "FTS5 for integrated lifecycle and no new runtime dependency; quality decision deferred"
    if real_models:
        hits = [Hit(str(i), str(i), name, text, {}, 0) for i, (name, text) in enumerate(documents.items())]
        timings = []
        for model in ("Xenova/ms-marco-MiniLM-L-6-v2", "Xenova/ms-marco-MiniLM-L-12-v2"):
            reranker = LocalReranker(service.rag.models_dir(service.settings), model, timeout=180)
            try:
                rows = []
                for query in queries:
                    started = perf_counter()
                    scores = reranker.score(query, hits)
                    rows.append({"query": query, "scores_in_fixed_candidate_order": scores,
                                 "seconds_including_first_load": perf_counter() - started})
                timings.append({"model": model, "license": "apache-2.0", "candidates": list(documents), "results": rows})
            finally:
                reranker.close()
        report["rerankers"] = timings
        embedder = service.embedder
        candidate = FastEmbedEmbedder(embedder.cache_dir, query_instruction=True)
        candidate._model = embedder._get()  # identical local weights; only the query instruction differs
        vectors = embedder.embed_documents(list(documents.values()))
        report["embedding_instruction"] = [
            {"query": query,
             "query_equals_plain_embedding": bool(np.allclose(embedder.embed_query(query),
                                                               embedder.embed_documents([query])[0])),
             "baseline_cosines": (vectors @ embedder.embed_query(query)).tolist(),
             "instruction_candidate_cosines": (vectors @ candidate.embed_query(query)).tolist()}
            for query in queries]
    report["quality_status"] = "NOT EVALUATED: synthetic operational comparison only, no relevance labels"
    return report
