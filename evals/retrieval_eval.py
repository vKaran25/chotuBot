"""Offline retrieval replay: strict reference-quote matching, not LLM relevance judgments."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import unicodedata

from evals.framework import CONTRACT, canonical_sha, load_contract, quantiles, read_json, sha
from evals.run_rag import ROOT, repository_file, require, save_report

SUPPLEMENT = ROOT / "evals/annotations/retrieval-evidence-v2.json"


def normal(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()


def matches(hit, evidence):
    if hit["source_id"] != evidence["doc_id"] or normal(evidence["quote"]) not in normal(hit["text"]):
        return False
    location = hit["location"]
    if evidence.get("page") is not None:
        return location.get("page") == evidence["page"]
    return (location.get("line_start", float("inf")) <= evidence["line_start"]
            and location.get("line_end", -1) >= evidence["line_end"])


def score_case(case, result, evidence, reference_status):
    hits = result["trace"]["ranked_hits"]
    require(len(hits) <= 5, "Expected at most five ranked hits.")
    row = {"id": case["id"], "answerable": case["answerable"],
           "generation_status_ignored": result["status"], "returned_chunks": len(hits),
           "reference_status": reference_status,
           "reference_match_precision_at_5": None, "reference_quote_recall_at_5": None,
           "retrieval_seconds": result["trace"]["retrieval_seconds"]}
    if not case["answerable"]:
        row["status"] = "not_applicable_no_positive_evidence"
        return row
    if not evidence:
        row["status"] = "missing_evidence"
        row["source_refs"] = case.get("source_refs", [])
        return row
    evidence = list({canonical_sha(e): e for e in evidence}.values())
    hit_matches = [[i for i, e in enumerate(evidence) if matches(hit, e)] for hit in hits]
    covered = sorted({i for indexes in hit_matches for i in indexes})
    row.update(status="scored", reference_match_precision_at_5=sum(bool(m) for m in hit_matches) / 5,
               reference_quote_recall_at_5=len(covered) / len(evidence),
               matched_chunks=sum(bool(m) for m in hit_matches), covered_quote_indexes=covered,
               expected_quotes=len(evidence), evidence=evidence,
               ranked_diagnostics=[{"rank": i, "source_id": h["source_id"], "score": h["score"],
                                    "score_type": result["trace"].get("score_type"),
                                    "matched_quote_indexes": found}
                                   for i, (h, found) in enumerate(zip(hits, hit_matches), 1)])
    return row


def summary(rows):
    scored = [r for r in rows if r["status"] == "scored"]
    return {"questions": len(rows), "scored": len(scored),
            "missing_evidence": sum(r["status"] == "missing_evidence" for r in rows),
            "not_applicable": sum(not r["answerable"] for r in rows),
            **{metric: sum(r[metric] for r in scored) / len(scored) if scored else None
               for metric in ("reference_match_precision_at_5", "reference_quote_recall_at_5")}}


def evaluate(trace_path, out):
    from app.rag.extract import validate_and_extract
    from evals.validate_golden import evidence_position

    contract, cases, sources = load_contract()
    trace = read_json(trace_path)
    require(trace["format"] == "rag-instrumented-v1" and trace["state"] == "completed"
            and trace["live"] and trace["contract_sha256"] == sha(CONTRACT)
            and trace["dataset_sha256"] == contract["dataset_sha256"], "Use completed real retrieval traces for this contract.")
    ids = [r["id"] for r in trace["results"]]
    require(len(ids) == len(set(ids)) == len(cases) and set(ids) == {c["id"] for c in cases},
            "Expected exactly one saved trace for every golden question.")
    require(trace["corpus"] == [{"id": s["doc_id"], "sha256": s["sha256"]} for s in sources],
            "Captured corpus differs from pinned sources.")
    extracted = {s["doc_id"]: validate_and_extract(s["filename"], repository_file(s["path"]).read_bytes())
                 for s in sources}
    corpus = {s["doc_id"]: {"units": (
        [{"page": part.location["page"], "text": part.text} for part in extracted[s["doc_id"]].sections]
        if s["path"].endswith(".pdf") else
        [{"page": None, "text": repository_file(s["path"]).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")}])}
        for s in sources}
    supplement = read_json(SUPPLEMENT) if SUPPLEMENT.exists() else {"cases": {}}
    require(set(supplement["cases"]) <= {c["id"] for c in cases if c["answerable"] and not c["evidence"]},
            "Supplement must not overwrite existing evidence or no-answer labels.")
    results = {r["id"]: r for r in trace["results"]}
    rows = []
    for case in cases:
        evidence = []
        for e in case["evidence"]:
            unit, offset = evidence_position(corpus, e)
            evidence.append({"doc_id": e["doc_id"], "quote": e["quote"], "page": unit["page"],
                             "line_start": unit["text"].count("\n", 0, offset) + 1,
                             "line_end": unit["text"].count("\n", 0, offset + len(e["quote"]) - 1) + 1})
        for e in supplement["cases"].get(case["id"], []):
            require(e["doc_id"] in {ref["doc_id"] for ref in case["source_refs"]}
                    and any(ref["doc_id"] == e["doc_id"] and e["page"] in ref["pdf_pages"]
                            for ref in case["source_refs"]), f"{case['id']}: evidence outside approved source pages.")
            page = next((p for p in corpus[e["doc_id"]]["units"] if p["page"] == e["page"]), None)
            require(page is not None and bool(normal(e["quote"])) and normal(e["quote"]) in normal(page["text"]),
                    f"{case['id']}: quote missing from pinned PDF page.")
            evidence.append(e)
        result = results[case["id"]]
        for hit in result["trace"]["ranked_hits"]:
            require(hit["source_id"] in extracted
                    and hit["document_id"] == trace["document_ids"][hit["source_id"]],
                    "Hit source identity differs from captured inventory.")
        rows.append(score_case(case, result, evidence,
                               "approved_dataset_quotes" if case["evidence"] else
                               supplement.get("status", "missing")))
    report = {"format": "retrieval-reference-match-v1", "phase": trace["phase"],
              "execution": "Offline replay of saved real retrieval; no model, network or retriever changes.",
              "trace_sha256": sha(trace_path), "contract_sha256": sha(CONTRACT),
              "supplement_sha256": sha(SUPPLEMENT) if SUPPLEMENT.exists() else None,
              "metric_code_sha256": sha(__file__), "summary": summary(rows),
              "by_reference_status": {status: summary([r for r in rows if r["reference_status"] == status
                                                      and r["answerable"]])
                                      for status in sorted({r["reference_status"] for r in rows if r["answerable"]})},
              "retrieval_latency_seconds": quantiles([r["retrieval_seconds"] for r in rows
                                                       if r["retrieval_seconds"] is not None]),
              "index_bytes": trace["performance"]["index_bytes"],
              "semantic_precision_at_5": None,
              "limitations": [
                  "Scores measure complete reference-quote matches, not exhaustive semantic relevance or atomic-claim coverage.",
                  "Unmatched chunks may still be relevant. Quotes split across chunks do not count as a complete match.",
                  "Original approved quotes and new source-verified draft excerpts are reported separately; no new human approval claimed.",
                  "Each distinct quote is an evidence unit; overlapping retrieved chunks cannot inflate quote recall.",
                  "Recall is a per-question macro average. Precision uses denominator five even when fewer chunks are returned.",
                  "No-answer cases have no positive evidence target and are excluded from these quality averages.",
                  "Latency/index measurements come from the recorded Phase 2 run, not a new benchmark."
              ], "results": rows}
    save_report(out, report, create=True)
    print(f"Processed {len(rows)} saved retrieval traces; scored {report['summary']['scored']} answerable questions.")
    for metric in ("reference_match_precision_at_5", "reference_quote_recall_at_5"):
        value = report["summary"][metric]
        print(f"{metric}: {value:.2%}" if value is not None else f"{metric}: unavailable")
    return report


def public_report(report):
    """Drop verbatim evidence quotes; keep every count needed to check the arithmetic."""
    return {**{k: v for k, v in report.items() if k != "results"},
            "results": [{k: v for k, v in row.items() if k != "evidence"} for row in report["results"]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--public-out", type=Path,
                        help="Also write a copy with verbatim evidence quotes removed.")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "backend"))
    report = evaluate(args.trace, args.out)
    if args.public_out:
        save_report(args.public_out, public_report(report), create=True)
        print(f"Public copy written to {args.public_out}")


if __name__ == "__main__":
    main()
