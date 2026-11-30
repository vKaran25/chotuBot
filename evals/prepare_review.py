"""Prepare source/evidence and retrieval-review sheets; never invent reviewer approvals."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path
import re
import sys

from evals.framework import CONTRACT, load_contract, metric_key, read_json, sha
from evals.run_rag import ROOT, repository_file, save_report, require


def prepare(out, trace_path=None):
    from app.rag.extract import validate_and_extract

    contract, cases, sources = load_contract()
    extracted = {s["doc_id"]: validate_and_extract(
        s["filename"], repository_file(s["path"]).read_bytes()) for s in sources}
    trace = read_json(trace_path) if trace_path else None
    if trace:
        require(trace["contract_sha256"] == sha(CONTRACT), "Trace contract changed.")
    results = {r["id"]: r for r in trace["results"]} if trace else {}
    review = {"format": "rag-evidence-review-v1", "contract_sha256": sha(CONTRACT),
              "trace_sha256": sha(trace_path) if trace_path else None,
              "note": "Candidates only. A human must group evidence, map claims, label relevance and review absence.",
              "open_reviews": contract["open_reviews"], "cases": {}}
    for case in cases:
        sections = []
        for evidence in case["evidence"]:
            normal_quote = re.sub(r"\s+", " ", evidence["quote"]).strip()
            for section in extracted[evidence["doc_id"]].sections:
                if normal_quote in re.sub(r"\s+", " ", section.text):
                    sections.append({"doc_id": evidence["doc_id"], "section_key": section.key,
                                     "location": section.location, "verified_quote": evidence["quote"]})
        for ref in case.get("source_refs", []):
            for section in extracted[ref["doc_id"]].sections:
                if not ref["pdf_pages"] or section.location.get("page") in ref["pdf_pages"]:
                    sections.append({"doc_id": ref["doc_id"], "section_key": section.key, **asdict(section)})
        result = results.get(case["id"], {})
        hits = result.get("trace", {}).get("ranked_hits", [])
        review["cases"][case["id"]] = {
            "status": "candidate", "reviewed_by": None,
            "question": case["question"], "expected_answer": case["expected_answer"],
            "atomic_claims": case["atomic_claims"], "approved_quotes": case["evidence"],
            "candidate_source_sections": sections,
            "required_evidence_groups": {},
            "absence_review": None if case["answerable"] else {
                "status": "pending", "checked_document_ids": [], "method_and_findings": None},
            "rubric_decision": None,
            "chunks": {metric_key(h): {"relevant": None, "evidence_groups": [], "hit": h} for h in hits},
        }
    save_report(out, review, create=True)
    return review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--trace", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "backend"))
    prepare(args.out, args.trace)
    print(f"Prepared review candidates: {args.out}. No human approval implied.")


if __name__ == "__main__":
    main()
