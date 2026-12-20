"""Generated local upload/query workload, never generation or held-out evaluation."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import platform
import tempfile
import threading
from time import perf_counter, process_time

from app.config import REPO_ROOT, Settings
from app.observability.diagnostics import ChatRequestStats, current_chat
from app.rag.config import RagSettings
from app.rag.retriever import SearchRequest
from app.rag.service import DocumentService
from app.storage import Storage
from evals.experiments.phase3_ingestion import generated_pdf
from evals.phase3_smoke import quantiles


def measured(function):
    import psutil

    process = psutil.Process()
    baseline = process.memory_info().rss
    samples = [baseline]
    stop = threading.Event()

    def sample():
        while not stop.wait(.05):
            samples.append(process.memory_info().rss)

    thread = threading.Thread(target=sample, daemon=True)
    stats = ChatRequestStats()
    token = current_chat.set(stats)
    started, cpu = perf_counter(), process_time()
    thread.start()
    try:
        value = function()
    finally:
        elapsed, used_cpu = perf_counter() - started, process_time() - cpu
        stop.set()
        thread.join()
        current_chat.reset(token)
    samples.append(process.memory_info().rss)
    return value, {"seconds": elapsed, "cpu_seconds": used_cpu, "rss_baseline_bytes": baseline,
                   "rss_peak_sampled_bytes": max(samples), "rss_after_bytes": samples[-1],
                   "ingestion": stats.ingestion}


def run(root: Path, *, real_models=False, sizes=(1, 10, 40, 100, 300), repeats=3,
        document_counts=(1, 10, 20, 100), cycles=30):
    if real_models and os.getenv("HF_HUB_OFFLINE") != "1":
        raise ValueError("cached-model workload requires HF_HUB_OFFLINE=1")
    if not 1 <= repeats <= 10 or not 1 <= cycles <= 100:
        raise ValueError("invalid workload repetitions")
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="load-", dir=root) as folder:
        settings = Settings(_env_file=None, CHOTU_PROVIDER="demo", CHOTU_DB_PATH=Path(folder) / "app.sqlite3",
                            NVIDIA_API_KEY="", LANGSMITH_API_KEY="", CHOTU_LANGSMITH_ENABLED=False)
        rag = RagSettings(_env_file=None, CHOTU_EMBEDDER="fastembed" if real_models else "hash",
                          CHOTU_CHUNKER="structured",
                          CHOTU_RETRIEVAL_STRATEGY="hybrid_rerank" if real_models else "hybrid",
                          CHOTU_MODELS_CACHE=REPO_ROOT / ".p3-work/models")
        service = DocumentService(settings, rag, Storage(settings.db_path), None)
        rows = []
        try:
            for pages in sizes:
                data = generated_pdf(pages)
                for repetition in range(repeats):
                    ws = service.create_workspace(f"size-{pages}-{repetition}")["id"]
                    cold = getattr(service.embedder, "_model", None) is None if real_models else False
                    document, upload = measured(lambda: service.upload(ws, "generated.pdf", data))
                    evidence, query = measured(lambda: service.search(SearchRequest(ws, "AVL deletion restores balance")))
                    rows.append({"pages": pages, "repetition": repetition, "embedding_cold_before": cold,
                                 "chunks": document["chunk_count"], "upload": upload,
                                 "query": query, "selected": len(evidence.hits)})
            # Same workspace, increasing corpus size: include repeated rebuild/index maintenance.
            ws = service.create_workspace("document-count")["id"]
            count_rows = []
            for number in range(1, max(document_counts) + 1):
                _, timing = measured(lambda: service.upload(ws, f"{number}.txt",
                                     f"ERR_LOAD_{number} local reset switch for record {number}.".encode()))
                if number in document_counts:
                    evidence, query = measured(lambda: service.search(SearchRequest(ws, f"ERR_LOAD_{number}")))
                    count_rows.append({"documents": number, "latest_upload": timing,
                                       "query": query, "selected": len(evidence.hits)})
            # A simultaneous local query/upload must see a coherent generation.
            barrier = threading.Barrier(2)

            def upload_concurrent():
                barrier.wait(timeout=10)
                return measured(lambda: service.upload(ws, "concurrent.pdf", generated_pdf(10)))

            def query_concurrent():
                barrier.wait(timeout=10)
                return measured(lambda: service.search(SearchRequest(ws, "ERR_LOAD_1")))

            with ThreadPoolExecutor(max_workers=2) as pool:
                uploading = pool.submit(upload_concurrent)
                querying = pool.submit(query_concurrent)
                document, upload_timing = uploading.result(timeout=300)
                evidence, query_timing = querying.result(timeout=300)
            # Fixed-corpus repeated use: never interpret growing corpus memory as a leak.
            stable_ws = service.create_workspace("sustained")["id"]
            stable = service.upload(stable_ws, "stable.txt", b"ERR_STABLE reset switch")
            sustained = []
            for number in range(cycles):
                _, timing = measured(lambda: service.reindex(stable_ws, stable["id"]))
                service.search(SearchRequest(stable_ws, "ERR_STABLE"))
                sustained.append(timing)
            return {
                "scope": "generated local operational workload only; no answer provider or acceptance dataset",
                "environment": {"platform": platform.platform(), "python": platform.python_version(),
                                "processor": platform.processor(), "logical_cpus": os.cpu_count()},
                "configuration": rag.model_dump(mode="json"), "index_version": service.index_version,
                "workload": {"sizes": list(sizes), "repeats": repeats, "document_counts": list(document_counts),
                             "sustained_cycles": cycles, "memory_sampling_seconds": .05},
                "size_runs": rows,
                "upload_by_size": {str(pages): quantiles([row["upload"]["seconds"] for row in rows if row["pages"] == pages])
                                   for pages in sizes},
                "document_count_runs": count_rows,
                "concurrent": {"upload": upload_timing, "query": query_timing,
                               "uploaded_chunks": document["chunk_count"], "selected": len(evidence.hits)},
                "sustained": sustained,
                "limitations": ["ASGI transport/browser feedback excluded; upload timing includes all local indexing stages.",
                               "Only the first embedding/model setup is cold; later runs share the process.",
                               "Sampled RSS can miss peaks; process CPU overlaps during the concurrency case.",
                               "Three samples give descriptive nearest-rank quantiles, not reliable tail estimates.",
                               "No measured bounds for adversarial parsing; no approved release gate inferred."],
            }
        finally:
            service.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached-models", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get("CHOTU_DISABLE_DOTENV") != "1":
        parser.error("set CHOTU_DISABLE_DOTENV=1")
    report = run(REPO_ROOT / ".p3-work", real_models=args.cached_models)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved generated local load profile: {args.output}")


if __name__ == "__main__":
    main()
