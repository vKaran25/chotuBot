"""Run only built-in synthetic retrieval examples. No path for loading an external corpus or dataset."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import tempfile
import subprocess
from time import perf_counter, process_time
from importlib.metadata import version

# Set before importing the application. Never read the owner's .env for this command.
os.environ["CHOTU_DISABLE_DOTENV"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
os.environ["CHOTU_LANGSMITH_ENABLED"] = "false"

from app.config import REPO_ROOT, Settings
from app.rag.config import RagSettings
from app.rag.service import DocumentService
from app.storage import Storage

DOCUMENTS = {
    "connection.md": "# Network connection\nERR_AUTH_42 means the session expired. Reset the local switch to reconnect.",
    "timeout.md": "# Request timing\nThe request timeout is thirty seconds. Use backoff before retrying a failed request.",
    "gardening.txt": "Water the fern once a week. Keep it away from direct sunlight.",
}
QUERIES = ["How do I reset ERR_AUTH_42?", "What is the request timeout?", "How often should I water the fern?",
           "zebra xylophone quantum"]


def quantiles(values):
    import math
    values = sorted(values)
    return {"n": len(values), "p50": values[math.ceil(len(values) * .5) - 1],
            "p95": values[math.ceil(len(values) * .95) - 1], "method": "nearest-rank"}


def run(root, *, real_models=False, storage=False, repeats=3):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    report = {"scope": "synthetic implementation smoke only; not a golden evaluation",
              "held_out_dataset": "NOT ACCESSED", "judge_evaluation": "NOT RUN",
              "quality_acceptance": "PENDING", "real_local_models": real_models,
              "environment": {"python": platform.python_version(), "platform": platform.system(),
                              "fastembed": version("fastembed"), "faiss": version("faiss-cpu"),
                              "tokenizers": version("tokenizers")},
              "corpus_sha256": hashlib.sha256(json.dumps(DOCUMENTS, sort_keys=True).encode()).hexdigest(),
              "strategies": []}
    report["source_revision"] = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT,
                                               capture_output=True, text=True, check=True).stdout.strip()
    paths = [*(REPO_ROOT / "backend/app/rag").glob("*.py"), REPO_ROOT / "backend/app/storage/documents.py"]
    report["implementation_source_sha256"] = {
        p.relative_to(REPO_ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    for strategy, chunker, fusion in (("dense", "legacy", "rrf"), ("dense", "structured", "rrf"),
                                     ("lexical", "structured", "rrf"), ("hybrid", "structured", "rrf"),
                                     ("hybrid", "structured", "weighted"), ("hybrid_rerank", "structured", "rrf")):
        with tempfile.TemporaryDirectory(prefix=f"{strategy}-", dir=root) as folder:
            settings = Settings(_env_file=None, CHOTU_PROVIDER="demo", CHOTU_DB_PATH=Path(folder) / "app.sqlite3",
                                NVIDIA_API_KEY="", LANGSMITH_API_KEY="", CHOTU_LANGSMITH_ENABLED=False)
            rag = RagSettings(_env_file=None, CHOTU_EMBEDDER="fastembed" if real_models else "hash",
                              CHOTU_CHUNKER=chunker, CHOTU_RETRIEVAL_STRATEGY=strategy,
                              CHOTU_MODELS_CACHE=root / "models", CHOTU_RERANK_TIMEOUT=180, CHOTU_FUSION=fusion,
                              # Hash mode disables reranking to exercise the cutoff fallback below;
                              # real-model runs use the shipped default policy.
                              **({} if real_models else {"CHOTU_SUPPORT_POLICY": "cutoff"}))
            service = DocumentService(settings, rag, Storage(settings.db_path), None)
            try:
                started = perf_counter()
                for name, text in DOCUMENTS.items():
                    service.upload("default", name, text.encode())
                build_seconds = perf_counter() - started
                results, times = [], []
                cpu_start = process_time()
                if not real_models and service.reranker:
                    # Exercise the real fallback path, not a fake claim of successful local reranking.
                    def disabled(*args):
                        raise RuntimeError("local model deliberately disabled in hash smoke")
                    service.reranker._score = disabled
                for iteration in range(repeats):
                    for query in QUERIES:
                        started = perf_counter()
                        turn = service._turn(query, None, "default")
                        elapsed = perf_counter() - started
                        times.append(elapsed)
                        diagnostic = getattr(service.retriever, "diagnostics", lambda: {})()
                        results.append({"synthetic_query_id": f"smoke-{QUERIES.index(query) + 1}",
                                        "query": query, "iteration": iteration, "seconds": elapsed,
                                        "overview": turn.overview, "diagnostics": diagnostic,
                                        "hits": [{"chunk_id": h.chunk_id, "document_id": h.document_id,
                                                  "filename": h.filename, "text": h.text, "location": h.location,
                                                  "scores": h.scores, "ranks": h.ranks} for h in turn.hits]})
                try:
                    import psutil
                    memory = psutil.Process().memory_info().rss
                except ImportError:
                    memory = None
                item = {"strategy": strategy, "chunker": chunker, "index_version": service.index_version,
                        "tokenizer_sha256_or_test_id": getattr(service._tokenizer, "identity", None),
                        "configuration": rag.model_dump(mode="json"), "build_seconds": build_seconds,
                        "timing_including_cold_start": quantiles(times), "cpu_seconds": process_time() - cpu_start,
                        "rss_after_bytes": memory, "memory_note": "point-in-time RSS, not peak",
                        "index_bytes": sum(p.stat().st_size for p in service.indexes.root.rglob("*") if p.is_file()),
                        "sqlite_bytes": settings.db_path.stat().st_size, "results": results}
                if storage and strategy == "dense" and chunker == "structured":
                    from evals.experiments.phase3_storage import compare_storage
                    ids, vectors = service.store.workspace_vectors("default", service.embedder.name, service.embedder.dim)
                    queries = [service.embedder.embed_query(q) for q in QUERIES]
                    item["storage_comparison"] = compare_storage(Path(folder) / "storage", vectors, queries,
                                                                 sqlite_bytes=settings.db_path.stat().st_size)
                if strategy == "hybrid_rerank":
                    from evals.experiments.phase3_options import compare_options
                    item["candidate_checks"] = compare_options(service, DOCUMENTS, QUERIES, real_models=real_models)
                report["strategies"].append(item)
            finally:
                service.close()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real-models", action="store_true", help="allow local public model downloads; no cloud inference")
    parser.add_argument("--storage", action="store_true", help="also compare Qdrant Local with the same synthetic vectors")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "evals/reports/phase3-synthetic.json")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    out = args.out.resolve()
    allowed = (REPO_ROOT / "evals/reports").resolve()
    if not out.is_relative_to(allowed):
        parser.error("reports must stay under evals/reports/")
    work = REPO_ROOT / ".p3-work"
    report = run(work, real_models=args.real_models, storage=args.storage, repeats=args.repeats)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Synthetic smoke report: {out}")
    print("Held-out dataset NOT ACCESSED; quality acceptance PENDING.")


if __name__ == "__main__":
    main()
