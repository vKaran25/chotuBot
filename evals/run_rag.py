"""Check golden v2, run document questions, then review answers and citations.

No network requests unless the run subcommand is selected. Live cloud calls
require --live. Reports are local/ignored; no automatic semantic judge is used.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "evals/datasets/golden_v2.jsonl"
META = DATASET.with_suffix(".meta.json")
SOURCE_DIR = ROOT / "evals/fixtures/private"
GRADES = {"pass", "fail", "pending"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def repository_file(relative):
    path = (ROOT / relative).resolve()
    require(path.is_relative_to(ROOT), "Source path leaves the repository.")
    return path


def load_dataset():
    meta = json.loads(META.read_text(encoding="utf-8"))
    data = DATASET.read_bytes()
    require(digest(data) == meta["question_file_sha256"], "Dataset checksum mismatch.")
    for name, checksum in (
        ("readable_file", "readable_sha256"),
        ("baseline_file", "baseline_sha256"),
        ("frozen_manifest_file", "frozen_manifest_sha256"),
    ):
        require(digest(repository_file(meta[name]).read_bytes()) == meta[checksum],
                f"Checksum mismatch: {meta[name]}")
    cases = [json.loads(line) for line in data.decode("utf-8").splitlines()]
    require([c["id"] for c in cases] == [f"RAG-{i:03d}" for i in range(1, 101)],
            "Expected consecutive RAG-001 through RAG-100.")
    baseline = [json.loads(line) for line in repository_file(meta["baseline_file"]).read_text(
        encoding="utf-8").splitlines()]
    require(cases[:70] == baseline, "The original 70 questions changed.")
    require(len({c["question"].strip().casefold() for c in cases}) == 100, "Duplicate question.")
    sources = {s["doc_id"]: s for s in meta["sources"]}
    require(len(sources) == 20, "Expected 20 source documents.")
    for case in cases:
        require(case["status"] == "approved", f"{case['id']} is not approved.")
        require(isinstance(case["question"], str) and 0 < len(case["question"]) <= 4000,
                f"{case['id']} has an invalid question.")
        require(isinstance(case["answerable"], bool) and bool(case["expected_answer"].strip()),
                f"{case['id']} has no reference answer or answerability label.")
        require(not case["answerable"] or bool(case["atomic_claims"]),
                f"{case['id']} needs required claims.")
        refs = expected_sources(case)
        require(bool(refs) and refs <= sources.keys(), f"{case['id']} has invalid source references.")
    require(sum(c["answerable"] for c in cases) == 88, "Answerability count changed.")
    require(meta["approval"]["question_ids"] == [c["id"] for c in cases[70:]]
            and bool(meta["approval"]["reviewed_by"]), "Missing new-item owner approval.")
    for source in sources.values():
        if source["path"] is not None:
            require(digest(repository_file(source["path"]).read_bytes()) == source["sha256"],
                    f"Source checksum mismatch: {source['doc_id']}")
    return cases, meta


def expected_sources(case):
    if case.get("source_refs"):
        return {s["doc_id"] for s in case["source_refs"]}
    if case["answerable"]:
        return {s["doc_id"] for s in case["evidence"]}
    return set(case["absence_check"]["target_doc_ids"])


def local_url(value):
    parsed = urlsplit(value)
    require(parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
            and parsed.username is None and parsed.password is None
            and parsed.path in {"", "/"} and not parsed.query and not parsed.fragment,
            "Use a local HTTP URL, e.g. http://127.0.0.1:8765.")
    return f"http://{parsed.hostname}:{parsed.port or 80}"


def save_report(path, report, *, create=False):
    # Never persist provider keys accidentally echoed by the model or source.
    body = re.sub(r"nvapi-[A-Za-z0-9_-]+", "[redacted]",
                  json.dumps(report, ensure_ascii=False, indent=2)) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if create:
        with path.open("x", encoding="utf-8", newline="\n") as out:
            out.write(body)
        return
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                            dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
        out.write(body)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class AppResponseError(ValueError):
    def __init__(self, status, code):
        self.status, self.code = status, code
        super().__init__(f"App returned HTTP {status} ({code}).")


def response_json(response):
    # Error response text may contain private data; do not print/persist it.
    if response.status_code not in {200, 201}:
        code = "unknown"
        try:
            candidate = response.json()["error"]["code"]
            if isinstance(candidate, str) and re.fullmatch(r"[a-z_]{1,60}", candidate):
                code = candidate
        except (ValueError, KeyError, TypeError):
            pass
        raise AppResponseError(response.status_code, code)
    return response.json()


def retry_delay(response, attempt):
    """Respect Retry-After; otherwise allow a full rate-limit window to clear."""
    value = response.headers.get("Retry-After", "")
    try:
        seconds = float(value)
    except ValueError:
        try:
            seconds = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            seconds = 0
    if not math.isfinite(seconds):
        seconds = 0
    return max(60 * 2**attempt, seconds)


def send_question(client, payload, retries):
    for attempt in range(retries + 1):
        response = client.post("/api/chat", json=payload)
        # This app wraps provider failures (including provider 429) as 503.
        # Its provider_unavailable path saves no completed exchange.
        code = None
        if response.status_code == 503:
            try:
                code = response.json().get("error", {}).get("code")
            except (ValueError, AttributeError):
                pass
        retryable = response.status_code == 429 or (
            response.status_code == 503 and code == "provider_unavailable")
        if not retryable or attempt == retries:
            return response_json(response)
        delay = retry_delay(response, attempt)
        print(f"HTTP {response.status_code}: waiting {delay:g}s before retry "
              f"{attempt + 1}/{retries}.", flush=True)
        sleep(delay)
    raise AssertionError("Unreachable retry state.")


def collect_case(client, case, workspace, model, documents, *, retries=3):
    started = monotonic()
    body = send_question(client, {
        "message": case["question"], "use_documents": True, "workspace_id": workspace,
        # Omit session_id: every case must start a fresh conversation.
    }, retries)
    require(body["usage"]["model"] == model, "Model changed during evaluation.")
    answer = body["message"]["content"]
    require(isinstance(answer, str) and bool(answer.strip()), "App returned an empty answer.")
    require(isinstance(body["session_id"], str)
            and re.fullmatch(r"[0-9a-f]{32}", body["session_id"])
            and isinstance(body["request_id"], str), "App returned an invalid session or request ID.")
    citations = body["citations"]
    require(isinstance(citations, list), "App returned invalid citations.")
    excerpts = []
    for citation in citations:
        citation_id = citation["id"]
        require(isinstance(citation_id, str) and re.fullmatch(r"[0-9a-f]{32}", citation_id),
                "Invalid citation identifier.")
        excerpt = response_json(client.get(f"/api/citations/{citation_id}"))
        require(excerpt["workspace_id"] == workspace
                and excerpt["document_id"] in documents.values()
                and excerpt["status"] == "ok"
                and isinstance(excerpt.get("text"), str), "Citation source is unavailable or outside the run.")
        excerpts.append(excerpt)
    cited_sources = {key for key, value in documents.items()
                     if any(c["document_id"] == value for c in excerpts)}
    return {
        "id": case["id"], "question": case["question"],
        "expected_answer": case["expected_answer"], "atomic_claims": case["atomic_claims"],
        "answerable": case["answerable"], "reference_evidence": case["evidence"],
        "source_refs": case.get("source_refs", []),
        "absence_scope": case.get("absence_scope", case.get("absence_check")),
        "answer": answer, "citations": excerpts,
        "expected_source_ids": sorted(expected_sources(case)),
        "cited_source_ids": sorted(cited_sources),
        "expected_source_coverage": (
            len(cited_sources & expected_sources(case)) / len(expected_sources(case))
            if case["answerable"] else None),
        "session_id": body["session_id"], "request_id": body["request_id"],
        "elapsed_seconds": round(monotonic() - started, 3),
        "status": "completed", "answer_grade": "pending", "grounding_grade": "pending",
        "reviewed_by": None, "review_notes": "",
    }


def prepare_sources(meta, agents_pdf, ostep_pdf):
    # Use the application's extractor, without loading a model or embeddings.
    sys.path.insert(0, str(ROOT / "backend"))
    from app.rag.extract import validate_and_extract

    supplied = {"PUB-11": agents_pdf, "PUB-12": ostep_pdf}
    missing = {row["doc_id"] for row in meta["sources"]
               if row["path"] is None and supplied[row["doc_id"]] is None}
    if missing:
        require(SOURCE_DIR.is_dir(), f"Put the two original PDFs in {SOURCE_DIR}.")
        by_pages = {}
        for path in sorted(SOURCE_DIR.iterdir()):
            if path.is_file() and path.suffix.lower() == ".pdf":
                extracted = validate_and_extract(path.stem + ".pdf", path.read_bytes())
                by_pages.setdefault(extracted.page_count, []).append(path)
        for doc_id, page_count in (("PUB-11", 30), ("PUB-12", 38)):
            if doc_id in missing:
                matches = by_pages.get(page_count, [])
                require(len(matches) == 1,
                        f"Expected exactly one {page_count}-page PDF in {SOURCE_DIR}; "
                        "supply --agents-pdf and --ostep-pdf explicitly if needed.")
                supplied[doc_id] = matches[0]
    sources = []
    for row in meta["sources"]:
        path = repository_file(row["path"]) if row["path"] else supplied[row["doc_id"]]
        data = path.read_bytes()
        checksum = digest(data)
        require(row["sha256"] is None or checksum == row["sha256"],
                f"Source checksum mismatch: {row['doc_id']}")
        extracted = validate_and_extract(row["filename"], data)
        if row.get("pdf_pages"):
            require(extracted.page_count == row["pdf_pages"],
                    f"{row['doc_id']} must be the supplied {row['pdf_pages']}-page PDF.")
        sources.append({**row, "sha256": checksum, "size_bytes": len(data), "data": data})
    return sources


def run_questions(client, cases, report, args):
    recorded = {r["id"] for r in report["results"]}
    for case in cases:
        if case["id"] not in report["selected_ids"] or case["id"] in recorded:
            continue
        if report["results"]:
            sleep(args.interval)
        try:
            result = collect_case(client, case, report["workspace_id"], report["model"],
                                  report["document_ids"], retries=args.retries)
        except Exception as exc:
            # Preserve every failure. Never automatically repeat an ambiguous request.
            result = {"id": case["id"], "status": "error", "error": type(exc).__name__}
            if isinstance(exc, AppResponseError):
                result.update(http_status=exc.status, error_code=exc.code)
            report["results"].append(result)
            save_report(args.out, report)
            if isinstance(exc, AppResponseError) and (
                    exc.status == 502 and exc.code == "malformed_model_output"):
                print(f"{case['id']}: malformed model output recorded; continuing.", flush=True)
                continue
            raise
        report["results"].append(result)
        save_report(args.out, report)
        print(f"{case['id']}: captured; grading pending", flush=True)


def run(args, cases, meta):
    import httpx

    require(not args.out.exists(), "Report already exists; choose a new --out path.")
    require(math.isfinite(args.interval) and args.interval >= (8 if args.live else 0),
            "Interval must be finite and at least 8 seconds for live, or 0 for demo.")
    require(math.isfinite(args.timeout) and args.timeout > 0, "--timeout must be finite and positive.")
    require(0 <= args.retries <= 5, "--retries must be between 0 and 5.")
    selected = set(args.ids.split(",")) if args.ids else {c["id"] for c in cases}
    require(bool(selected) and selected <= {c["id"] for c in cases}, "Unknown or empty --ids.")
    url = local_url(args.base_url)
    sources = prepare_sources(meta, args.agents_pdf, args.ostep_pdf)
    with httpx.Client(base_url=url, timeout=httpx.Timeout(args.timeout, connect=10),
                      trust_env=False, follow_redirects=False) as client:
        settings = response_json(client.get("/api/settings"))
        provider = "nim" if args.live else "demo"
        require(settings["provider"] == provider, "App provider differs; use --live only for NIM.")
        require(not args.live or settings["key_configured"], "Configure the app's NIM key first.")
        report = {
            "format": "rag-eval-v1", "created_at": datetime.now(timezone.utc).isoformat(),
            "dataset_sha256": meta["question_file_sha256"],
            "metadata_sha256": digest(META.read_bytes()), "provider": provider, "model": settings["model"],
            "mode": "live" if args.live else "demo-smoke", "base_url": url,
            "request_policy": {"sequential": True, "interval_seconds": args.interval,
                               "read_timeout_seconds": args.timeout, "retries": args.retries,
                               "owner_reported_provider_rpm_limit": 40},
            "selected_ids": [c["id"] for c in cases if c["id"] in selected],
            "sources": [{k: v for k, v in s.items() if k != "data"} for s in sources],
            "corpus_sha256": digest(json.dumps(
                [(s["doc_id"], s["sha256"]) for s in sources]).encode()),
            "limitations": meta["limitations"],
            "metric_note": "Source coverage is citation-source overlap, not retrieval recall or factual correctness.",
            "results": [], "document_ids": {}, "state": "preparing",
        }
        save_report(args.out, report, create=True)
        try:
            workspace = response_json(client.post("/api/workspaces", json={
                "name": "golden-eval-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"),
            }))["id"]
            report["workspace_id"] = workspace
            save_report(args.out, report)
            if args.live:
                # --live explicitly authorizes sending this evaluation corpus to the configured provider.
                response_json(client.put(f"/api/workspaces/{workspace}/consent", json={"allowed": True}))
            documents = {}
            for source in sources:
                uploaded = response_json(client.post("/api/documents",
                    data={"workspace_id": workspace},
                    files={"file": (source["filename"], source["data"])}))
                require(uploaded["status"] == "indexed", "Document did not finish indexing.")
                documents[source["doc_id"]] = uploaded["id"]
                report["document_ids"] = documents.copy()
                save_report(args.out, report)
            report["state"] = "running"
            run_questions(client, cases, report, args)
            report["state"] = "completed"
        except (httpx.RequestError, ValueError, KeyError, TypeError):
            report["state"] = "error"
            raise
        finally:
            save_report(args.out, report)
    return summary(report)


def resume(args, cases, meta):
    import httpx

    report = load_report(args.report)
    require(report["state"] in {"error", "running"}, "Only an interrupted/failed run can be resumed.")
    require(report["dataset_sha256"] == meta["question_file_sha256"]
            and report["metadata_sha256"] == digest(META.read_bytes()), "Dataset or metadata changed.")
    require(report["provider"] == ("nim" if args.live else "demo"),
            "Use --live to resume an explicitly authorized NIM run.")
    policy = report["request_policy"]
    args.out = args.report
    args.interval, args.timeout, args.retries = (
        policy["interval_seconds"], policy["read_timeout_seconds"], policy["retries"])
    require(math.isfinite(args.interval) and args.interval >= (8 if args.live else 0)
            and math.isfinite(args.timeout) and args.timeout > 0
            and isinstance(args.retries, int) and 0 <= args.retries <= 5, "Invalid saved request policy.")
    sources = prepare_sources(meta, args.agents_pdf, args.ostep_pdf)
    require([(s["doc_id"], s["sha256"]) for s in sources] == [
        (s["doc_id"], s["sha256"]) for s in report["sources"]], "Source files changed.")
    with httpx.Client(base_url=local_url(report["base_url"]),
                      timeout=httpx.Timeout(args.timeout, connect=10),
                      trust_env=False, follow_redirects=False) as client:
        settings = response_json(client.get("/api/settings"))
        require(settings["provider"] == report["provider"] and settings["model"] == report["model"],
                "App provider/model changed.")
        require(not args.live or settings["key_configured"], "Configure the app's NIM key first.")
        inventory = response_json(client.get("/api/documents", params={
            "workspace_id": report["workspace_id"]}))["documents"]
        documents = {d["id"]: d for d in inventory}
        require(set(documents) == set(report["document_ids"].values()),
                "Evaluation workspace documents changed.")
        for source in sources:
            doc = documents[report["document_ids"][source["doc_id"]]]
            require(doc["filename"] == source["filename"] and doc["size_bytes"] == source["size_bytes"]
                    and doc["status"] == "indexed", "Evaluation workspace source changed.")
        report.setdefault("continuations", []).append({
            "at": datetime.now(timezone.utc).isoformat(), "previous_state": report["state"],
            "policy": "Skip every recorded attempt, including errors; do not cherry-pick retries.",
        })
        report["state"] = "running"
        save_report(args.out, report)
        try:
            run_questions(client, cases, report, args)
            report["state"] = "completed"
        except Exception:
            report["state"] = "error"
            raise
        finally:
            save_report(args.out, report)
    return summary(report)


def load_report(path):
    report = json.loads(path.read_text(encoding="utf-8"))
    require(report.get("format") == "rag-eval-v1", "Unsupported report format.")
    selected = report["selected_ids"]
    require(isinstance(selected, list) and bool(selected) and len(set(selected)) == len(selected),
            "Invalid report selection.")
    ids = [r["id"] for r in report["results"]]
    require(len(set(ids)) == len(ids) and set(ids) <= set(selected), "Invalid report result IDs.")
    for result in report["results"]:
        require(result["status"] in {"completed", "error"}, "Invalid result status.")
        if result["status"] == "completed":
            for field in ("answer_grade", "grounding_grade"):
                require(result[field] in GRADES, "Grades must be pass, fail or pending.")
            if any(result[f] != "pending" for f in ("answer_grade", "grounding_grade")):
                require(bool((result.get("reviewed_by") or "").strip()), "Graded result needs a reviewer.")
    return report


def summary(report):
    completed = [r for r in report["results"] if r["status"] == "completed"]
    errors = sum(r["status"] == "error" for r in report["results"])
    unrun = len(report["selected_ids"]) - len(report["results"])
    print(f"Captured {len(completed)}/{len(report['selected_ids'])}; errors {errors}; unrun {unrun}.")
    pending = 0
    failed = 0
    for field in ("answer_grade", "grounding_grade"):
        counts = Counter(r[field] for r in completed)
        pending += counts["pending"]
        failed += counts["fail"]
        print(f"{field}: {counts['pass']} pass, {counts['fail']} fail, {counts['pending']} pending.")
    if report["mode"] == "demo-smoke":
        print("Demo smoke only: no real-model accuracy claim.")
    elif not (pending or errors or unrun) and report["state"] == "completed":
        passed = sum(r["answer_grade"] == r["grounding_grade"] == "pass" for r in completed)
        print(f"Human-reviewed answer+grounding pass rate: {passed}/{len(completed)} "
              f"({passed / len(completed):.1%}).")
    else:
        print("No final accuracy score: run or human grading is incomplete.")
    return 2 if pending or errors or unrun or report["state"] != "completed" else int(bool(failed))


def review(path, reviewer):
    report = load_report(path)
    for result in report["results"]:
        if result["status"] != "completed" or all(
                result[f] != "pending" for f in ("answer_grade", "grounding_grade")):
            continue
        print(f"\n{result['id']}: {result['question']}\n\nREFERENCE: {result['expected_answer']}")
        print("REQUIRED CLAIMS:", json.dumps(result["atomic_claims"], ensure_ascii=False))
        print("REFERENCE LOCATIONS:", json.dumps(
            result["source_refs"] or result["reference_evidence"], ensure_ascii=False))
        if not result["answerable"]:
            print("ABSENCE SCOPE:", json.dumps(result["absence_scope"], ensure_ascii=False))
        print(f"\nACTUAL: {result['answer']}\n\nCITATIONS:")
        print(json.dumps(result["citations"], ensure_ascii=False, indent=2))
        for field in ("answer_grade", "grounding_grade"):
            while True:
                grade = input(f"{field} [pass/fail/pending; q to stop]: ").strip().lower()
                if grade == "q":
                    save_report(path, report)
                    return summary(report)
                if grade in GRADES:
                    result[field] = grade
                    result["reviewed_by"] = reviewer
                    result["reviewed_at"] = datetime.now(timezone.utc).isoformat()
                    save_report(path, report)
                    break
        result["review_notes"] = input("Review notes (optional): ").strip()
        save_report(path, report)
    return summary(report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Validate dataset structure, hashes and existing sources offline.")
    execute = commands.add_parser("run", help="Create an isolated evaluation workspace and capture replies.")
    execute.add_argument("--agents-pdf", type=Path, help="Default: discover the 30-page PDF in evals/fixtures/private.")
    execute.add_argument("--ostep-pdf", type=Path, help="Default: discover the 38-page PDF in evals/fixtures/private.")
    execute.add_argument("--base-url", default="http://127.0.0.1:8765")
    execute.add_argument("--out", type=Path, required=True)
    execute.add_argument("--ids", help="Optional comma-separated IDs for a small smoke run.")
    execute.add_argument("--interval", type=float, default=8)
    execute.add_argument("--timeout", type=float, default=600,
                         help="Seconds to wait without response data (default: 600).")
    execute.add_argument("--retries", type=int, default=3,
                         help="Retries for explicit 429 or provider_unavailable only (default: 3).")
    execute.add_argument("--live", action="store_true",
                         help="Authorize NIM calls and corpus sharing consent in the new evaluation workspace.")
    continuation = commands.add_parser("resume", help="Continue unrun cases in the existing workspace; retain errors.")
    continuation.add_argument("--report", type=Path, required=True)
    continuation.add_argument("--live", action="store_true")
    continuation.add_argument("--agents-pdf", type=Path)
    continuation.add_argument("--ostep-pdf", type=Path)
    grading = commands.add_parser("review", help="Human-grade saved replies; makes no network calls.")
    grading.add_argument("--report", type=Path, required=True)
    grading.add_argument("--reviewer", required=True)
    show = commands.add_parser("summary", help="Summarize saved grades; makes no network calls.")
    show.add_argument("--report", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "summary":
            return summary(load_report(args.report))
        if args.command == "review":
            require(bool(args.reviewer.strip()), "Provide a reviewer name.")
            return review(args.report, args.reviewer.strip())
        cases, meta = load_dataset()
        if args.command == "check":
            print("VALID: 100 owner-approved questions, 88 answerable, 12 unanswerable; v1 unchanged.")
            print("New PDF bytes/permissions and expanded-corpus absence are not independently verified.")
            return 0
        if args.command == "resume":
            return resume(args, cases, meta)
        return run(args, cases, meta)
    except KeyboardInterrupt:
        print("Stopped. Saved results remain available; ambiguous requests are not automatically retried.")
        return 130
    except EOFError:
        print("Review input ended; grades already entered were saved.")
        return 2
    except Exception as exc:
        # Avoid echoing provider errors, request URLs or source text containing secrets.
        if isinstance(exc, (ValueError, OSError)):
            print("Evaluation stopped:", re.sub(r"nvapi-[A-Za-z0-9_-]+", "[redacted]", str(exc)))
        else:
            print(f"Evaluation stopped ({type(exc).__name__}); inspect local app logs.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
