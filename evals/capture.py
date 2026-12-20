"""Capture the real local ASGI pipeline without exposing a trace API or changing production code."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from dataclasses import asdict
from datetime import datetime, timezone
import importlib.metadata
import platform
from pathlib import Path
import sys
import subprocess
import threading
from time import monotonic, process_time
from unittest.mock import patch

from evals.framework import CONTRACT, canonical_sha, load_contract, quantiles, read_json, sha
from evals.run_rag import ROOT, AppResponseError, collect_case, repository_file, require, response_json, save_report
from evals.retrieval_depth import collect_extra_depth


def code_fingerprint(paths):
    return canonical_sha({p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(paths)})


def retrieval_identity(service, rag):
    service._prepare_tokenizer()  # load identity only; do not migrate a workspace before resume validation
    return {"settings": rag.model_dump(mode="json", exclude={"rag_dir", "models_cache_dir"}),
            "index_version": service.index_version, "embedder": service.embedder.name,
            "tokenizer": getattr(service._tokenizer, "identity", None)}


def require_resume_identity(recorded, current):
    require(recorded == current, "Resume retrieval, labels, corpus, code or environment changed.")


class Resources:
    """Sample only this isolated application's process, not the user's other applications."""
    def __enter__(self):
        import psutil

        self.process = psutil.Process()
        self.baseline = self.peak = self.process.memory_info().rss
        self.cpu, self.started = process_time(), monotonic()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)
        self.thread.start()
        return self

    def sample(self):
        while not self.stop.wait(0.05):
            self.peak = max(self.peak, self.process.memory_info().rss)

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()
        self.peak = max(self.peak, self.process.memory_info().rss)
        self.result = {"rss_baseline_bytes": self.baseline, "rss_peak_sampled_bytes": self.peak,
                       "cpu_seconds": process_time() - self.cpu,
                       "end_to_end_seconds": monotonic() - self.started,
                       "scope": "in-process ASGI request; excludes citation-detail fetches and judge",
                       "memory_sample_interval_seconds": 0.05}


def hit_record(hit, documents, rank):
    reverse = {value: key for key, value in documents.items()}
    return {**asdict(hit), "source_id": reverse[hit.document_id], "rank": rank}


def capture_one(client, services, case, report):
    docs = services.documents
    trace = {"ranked_hits": [], "delivered_hits": [], "usage_records": [],
             "retrieval_seconds": None, "fallback": None,
             "index_cached_before": report["workspace_id"] in docs.indexes._cache}
    retrieve, turn, add_usage = docs.retriever.retrieve, docs._turn, services.storage.add_usage
    search_calls = []
    trace["searches"] = []

    def recorded_retrieve(*args, **kwargs):
        captured_generation = docs.store.generation(args[0])
        search_calls.append((args, kwargs, captured_generation))
        started = monotonic()
        try:
            hits = retrieve(*args, **kwargs)
        finally:
            trace["retrieval_seconds"] = monotonic() - started
        trace["ranked_hits"] = [hit_record(h, report["document_ids"], i)
                                for i, h in enumerate(hits, 1)]
        # Other retrievers' scores are not cosine merely because Hit has a score field.
        trace["score_type"] = ("cosine_similarity" if type(docs.retriever).__name__ == "FaissRetriever"
                               else "retriever_specific")
        if hasattr(docs.retriever, "diagnostics"):
            trace["retrieval_diagnostics"] = docs.retriever.diagnostics()
        trace["searches"].append({"ranked_hits": list(trace["ranked_hits"]),
                                  "diagnostics": trace.get("retrieval_diagnostics", {}),
                                  "seconds": trace["retrieval_seconds"], "generation": captured_generation})
        return hits

    def recorded_turn(*args, **kwargs):
        value = turn(*args, **kwargs)
        trace["fallback"] = value.overview
        trace["delivered_hits"] = [hit_record(h, report["document_ids"], i)
                                   for i, h in enumerate(value.hits, 1)]
        original_input = value.model_input

        def model_input(question):
            text = original_input(question)
            trace["model_input"] = text
            return text

        value.model_input = model_input
        return value

    def recorded_usage(record):
        trace["usage_records"].append(record.copy())
        return add_usage(record)

    with ExitStack() as stack:
        stack.enter_context(patch.object(docs.retriever, "retrieve", recorded_retrieve))
        stack.enter_context(patch.object(docs, "_turn", recorded_turn))
        stack.enter_context(patch.object(services.storage, "add_usage", recorded_usage))
        # Measure the chat request only, not the later citation GETs inside collect_case.
        post = client.post

        # Keep the resource object accessible even when the request fails.
        resource_samples = []

        def measured_post(url, **kwargs):
            if url != "/api/chat":
                return post(url, **kwargs)
            with Resources() as resources:
                resource_samples.append(resources)
                response = post(url, **kwargs)
            if response.status_code == 200:
                # Preserve a received answer even if a later citation-detail GET fails.
                trace["response"] = response.json()
            return response

        stack.enter_context(patch.object(client, "post", measured_post))
        try:
            result = collect_case(client, case, report["workspace_id"], report["model"],
                                  report["document_ids"], retries=0)
        except Exception as exc:
            result = {"id": case["id"], "status": "error", "error": type(exc).__name__}
            if isinstance(exc, AppResponseError):
                result.update(http_status=exc.status, error_code=exc.code)
        trace["resources"] = [r.result for r in resource_samples]
    if len(search_calls) > 1:
        trace["ranked_hits"] = []
        trace["ranked_hits_status"] = "unavailable_as_single_ranking; see per-search lists"
    if search_calls and result.get("status") != "error":
        extra_queries = []
        for args, kwargs, captured_generation in search_calls:
            started = monotonic()
            try:
                with docs._mutate:
                    before = docs.store.generation(args[0])
                    extra = collect_extra_depth(retrieve, args, kwargs)
                    after = docs.store.generation(args[0])
                extra_queries.append({
                    "status": "available" if before == after == captured_generation else "unavailable",
                    "requested_depth": 10,
                    "hits": [hit_record(h, report["document_ids"], i) for i, h in enumerate(extra, 1)]
                            if before == after == captured_generation else [],
                    "generation": before, "seconds": monotonic() - started,
                    "diagnostics": getattr(docs.retriever, "diagnostics", lambda: {})(),
                })
            except Exception as exc:
                extra_queries.append({"status": "unavailable", "requested_depth": 10,
                                      "error": type(exc).__name__, "seconds": monotonic() - started})
        trace["evaluation_depth"] = {
            "status": "available" if all(row["status"] == "available" for row in extra_queries) else "unavailable",
            "requested_depth": 10, "subqueries": extra_queries,
            "scope": "separate local reads after response; excluded from generation/response resource samples",
        }
    result["trace"] = trace
    return result


def capture(args, gate=None):
    import psutil
    from fastapi.testclient import TestClient
    from app.config import Settings
    from app.main import create_app
    from app.rag.config import RagSettings, CHUNK_SIZE, CHUNK_OVERLAP, TOP_K

    contract, cases, sources = load_contract()
    selected = args.ids.split(",") if args.ids else [c["id"] for c in cases]
    require(len(set(selected)) == len(selected) and set(selected) <= {c["id"] for c in cases},
            "Invalid question selection.")
    require(not args.out.exists() or args.resume, "Output exists; use --resume or a new path.")
    state = args.out.resolve().with_suffix(".state")
    require(state.is_relative_to(ROOT / "evals/reports"), "Capture outputs must be under evals/reports/.")
    settings = Settings(CHOTU_DB_PATH=state / "app.sqlite3", CHOTU_PROVIDER="nim" if args.live else "demo",
                        CHOTU_DEFAULT_MODEL=contract["generator_model"], CHOTU_LANGSMITH_ENABLED=False)
    require(not args.live or settings.key_configured,
            "Configure NVIDIA_API_KEY locally in .env; never paste it into chat.")
    rag = RagSettings(CHOTU_RAG_DIR=state / "rag", CHOTU_EMBEDDER="fastembed" if args.live else "hash",
                      CHOTU_CHUNKER="legacy" if args.phase == "p2" else "structured",
                      CHOTU_RETRIEVAL_STRATEGY="dense" if args.phase == "p2" else "hybrid_rerank",
                      CHOTU_BGE_QUERY_INSTRUCTION=False,
                      **({"CHOTU_SUPPORT_POLICY": "cutoff"} if args.phase == "p2" else {}))
    app = create_app(settings, rag_settings=rag, callbacks=[])
    services = app.state.services
    require(services.chat.effective_model() == contract["generator_model"],
            "Stored/allowed generator selection differs from the frozen contract.")
    application_sha = code_fingerprint((ROOT / "backend/app").rglob("*.py"))
    capture_files = [ROOT / "evals" / name for name in
                     ("capture.py", "retrieval_depth.py", "nim_judge.py", "framework.py", "run_rag.py",
                      "retrieval_eval.py", "deepeval_eval.py")]
    capture_sha = code_fingerprint([*capture_files, *(ROOT / "evals/metrics").glob("*.py")])
    generator_files = [*(ROOT / "backend/app/agent").rglob("*.py"),
                       *(ROOT / "backend/app/models").rglob("*.py"),
                       *(ROOT / "backend/app/tools").rglob("*.py"), ROOT / "backend/app/rag/answer.py"]
    generator = {"model": contract["generator_model"], "code_sha256": code_fingerprint(generator_files),
                  "temperature": 0, "max_tool_rounds": settings.max_tool_rounds,
                  "history_message_limit": settings.history_message_limit,
                  "allowed_models": [model.model_dump(mode="json") for model in services.chat._models],
                 "dependencies": {p: importlib.metadata.version(p) for p in
                                  ("langchain-core", "langgraph", "langchain-nvidia-ai-endpoints")}}
    runtime_dependencies = {p: importlib.metadata.version(p) for p in
                            ("fastembed", "faiss-cpu", "langchain-nvidia-ai-endpoints", "tokenizers",
                              "numpy", "pypdf")}
    effective_retrieval = retrieval_identity(services.documents, rag)
    resume_identity = {
        "retrieval": effective_retrieval, "application": application_sha, "capture": capture_sha,
        "generator": canonical_sha(generator), "contract": sha(CONTRACT), "cases": canonical_sha(cases),
        "corpus": canonical_sha(sources), "python": sys.version, "platform": platform.platform(),
        "dependencies": runtime_dependencies, "selected_ids": selected, "phase": args.phase, "live": args.live,
    }
    if args.resume:
        report = read_json(args.out)
        require_resume_identity(report.get("resume_identity"), resume_identity)
        require(report["state"] != "completed", "Completed capture is immutable; choose a new report for retries.")
        require(report["contract_sha256"] == sha(CONTRACT) and report["application_sha256"] == application_sha
                and report["capture_fingerprint"] == capture_sha
                and report["generator_fingerprint"] == canonical_sha(generator)
                and report["environment"]["dependencies"] == runtime_dependencies
                and report["selected_ids"] == selected and report["phase"] == args.phase
                and report["live"] == args.live, "Resume contract, application or selection changed.")
        inventory = services.documents.store.list_documents(report["workspace_id"])
        require({d["id"]: d["sha256"] for d in inventory} ==
                {report["document_ids"][s["doc_id"]]: s["sha256"] for s in sources},
                "Resume workspace/source hashes changed.")
    else:
        state.mkdir(parents=True, exist_ok=True)
        report = {"format": "rag-instrumented-v1", "capture_schema_revision": 2, "phase": args.phase, "live": args.live,
                  "created_at": datetime.now(timezone.utc).isoformat(),
                   "contract_sha256": sha(CONTRACT), "application_sha256": application_sha,
                   "resume_identity": resume_identity,
                  "application_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                                       capture_output=True, text=True, check=True).stdout.strip(),
                  "capture_fingerprint": capture_sha,
                  "generator_fingerprint": canonical_sha(generator), "generator": generator,
                  "dataset_sha256": contract["dataset_sha256"],
                  "corpus": [{"id": s["doc_id"], "sha256": s["sha256"]} for s in sources],
                  "model": contract["generator_model"], "document_ids": {}, "selected_ids": selected,
                  "capture_policy": {"http_timeout_seconds": 600, "provider_call_spacing_seconds": 2,
                                     "retry_statuses": [429, 503], "max_provider_attempts": 4,
                                     "ambiguous_transport_retry": False,
                                     "scope": "This evaluator only; other apps sharing the key must stay idle."},
                   "retrieval_config": {"embedder": services.documents.embedder.name,
                                        "chunk_size": CHUNK_SIZE if rag.chunker == "legacy" else None,
                                        "chunk_overlap": CHUNK_OVERLAP if rag.chunker == "legacy" else None,
                                        "chunker": rag.chunker, "index_version": services.documents.index_version,
                                        "chunk_tokens": rag.chunk_tokens if rag.chunker == "structured" else None,
                                        "overlap_tokens": rag.overlap_tokens if rag.chunker == "structured" else None,
                                        "strategy": rag.retrieval_strategy, "fusion": rag.fusion,
                                        "settings": rag.model_dump(mode="json", exclude={"rag_dir", "models_cache_dir"}),
                                        "reranker_model": rag.reranker_model if services.documents.reranker else None,
                                        "top_k": TOP_K,
                                        "min_score": (services.documents.retriever.min_score
                                                      if rag.retrieval_strategy in {"dense", "lexical"} else None)},
                  "environment": {"python": sys.version, "platform": platform.platform(),
                                  "cpu": platform.processor(), "logical_cpus": psutil.cpu_count(),
                                  "ram_bytes": psutil.virtual_memory().total,
                                  "dependencies": runtime_dependencies},
                  "calibration_status": "pending", "state": "preparing", "results": []}
        save_report(args.out, report, create=True)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        if not args.resume:
            workspace = response_json(client.post("/api/workspaces", json={
                "name": "eval-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")}))["id"]
            report["workspace_id"] = workspace
            save_report(args.out, report)
            if args.live:
                response_json(client.put(f"/api/workspaces/{workspace}/consent", json={"allowed": True}))
            for source in sources:
                uploaded = response_json(client.post("/api/documents", data={"workspace_id": workspace},
                    files={"file": (source["filename"], repository_file(source["path"]).read_bytes())}))
                require(uploaded["status"] == "indexed", "Upload did not finish indexing.")
                report["document_ids"][source["doc_id"]] = uploaded["id"]
                save_report(args.out, report)
        report["state"] = "running"
        save_report(args.out, report)
        recorded = {r["id"] for r in report["results"]}
        try:
            for case in cases:
                if case["id"] not in selected or case["id"] in recorded:
                    continue
                call_start = len(gate.calls) if gate is not None else 0
                result = capture_one(client, services, case, report)
                result["trace"]["provider_calls"] = gate.calls[call_start:] if gate is not None else []
                report["results"].append(result)
                save_report(args.out, report)
                print(f"{case['id']}: {result['status']} (retrieval trace saved)", flush=True)
            report["state"] = "completed"
        finally:
            calls = [c for r in report["results"] for c in r["trace"].get("provider_calls", [])]
            usage = [c["usage"] for c in calls if isinstance(c.get("usage"), dict)]
            report["performance"] = {
                "retrieval_seconds": quantiles([r["trace"]["retrieval_seconds"] for r in report["results"]
                                                if r["trace"]["retrieval_seconds"] is not None]),
                "end_to_end_seconds": quantiles([p["end_to_end_seconds"] for r in report["results"]
                                                for p in r["trace"]["resources"]]),
                "index_bytes": sum(p.stat().st_size for p in (state / "rag/indexes").rglob("*") if p.is_file()),
                "sqlite_bytes_including_vectors": sum(p.stat().st_size for p in state.glob("app.sqlite3*")),
                "generator_provider_usage": {
                    "http_calls": len(calls), "calls_with_usage": len(usage),
                    "calls_without_usage": len(calls) - len(usage),
                    "reported_prompt_tokens": sum(u.get("prompt_tokens", 0) for u in usage),
                    "reported_completion_tokens": sum(u.get("completion_tokens", 0) for u in usage),
                    "note": "Known usage only; missing provider usage is unknown, not zero."},
                "cost": {"access": "owner-reported free NIM" if args.live else "offline",
                         "estimated_billed_usd": None, "note": "No monetary tariff configured; tokens recorded separately."},
                "scope": "Index built during ingestion; cache flag saved per question. Same isolated process; generation errors included."}
            save_report(args.out, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("p2", "p3"), required=True)
    parser.add_argument("--live", action="store_true", help="Authorize real generation and corpus sharing.")
    parser.add_argument("--ids")
    parser.add_argument("--resume", action="store_true", help="Skip all saved attempts, including errors.")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "backend"))
    if args.live:
        from evals.nim_judge import provider_throttle
        with provider_throttle() as gate:
            capture(args, gate)
    else:
        capture(args)


if __name__ == "__main__":
    main()
