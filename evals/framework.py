"""Offline contracts, reviewed metric arithmetic and paired comparison helpers."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re

from evals.run_rag import ROOT, load_dataset, repository_file, require

CONTRACT = ROOT / "evals/contract.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical_sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_contract(*, require_private=True):
    contract = read_json(CONTRACT)
    cases, meta = load_dataset()
    require(sha(repository_file(contract["dataset"])) == contract["dataset_sha256"],
            "Frozen dataset changed.")
    require(sha(repository_file(contract["source_metadata"])) == contract["source_metadata_sha256"],
            "Frozen source metadata changed.")
    additions = {s["doc_id"]: s for s in contract["additional_sources"]}
    sources = [{**s, **additions.get(s["doc_id"], {})} for s in meta["sources"]]
    for source in sources:
        path = repository_file(source["path"])
        if not path.exists() and source["doc_id"] in additions and not require_private:
            continue
        require(sha(path) == source["sha256"], f"Source checksum mismatch: {source['doc_id']}")
    return contract, cases, sources


def quantiles(values):
    values = sorted(values)
    return {"n": len(values), **{
        f"p{p}": values[math.ceil(p / 100 * len(values)) - 1] if values else None
        for p in (50, 95)
    }, "method": "nearest-rank"}


def metric_key(hit):
    """Stable across regenerated application document/chunk IDs."""
    return canonical_sha({k: hit[k] for k in ("source_id", "text", "location")})


def reviewed_retrieval(hits, annotation, *, answerable):
    """Only complete, independently reviewed labels produce quality scores."""
    require(len(hits) <= 5, "Expected at most five ranked hits.")
    if not annotation or annotation.get("status") != "approved" or not annotation.get("reviewed_by"):
        return {"precision_at_5": None, "recall_at_5": None, "status": "review_pending"}
    labels = annotation["chunks"]
    relevant = []
    covered = set()
    groups = set(annotation["required_evidence_groups"])
    for hit in hits:
        label = labels.get(metric_key(hit))
        if label is None or not isinstance(label.get("relevant"), bool):
            return {"precision_at_5": None, "recall_at_5": None, "status": "unjudged_chunk"}
        require(set(label["evidence_groups"]) <= groups, "Unknown evidence group.")
        require(label["relevant"] or not label["evidence_groups"],
                "A chunk covering required evidence cannot be labeled irrelevant.")
        relevant.append(label["relevant"])
        covered.update(label["evidence_groups"])
    require(not answerable or bool(groups), "Answerable case requires reviewed evidence groups.")
    return {"precision_at_5": sum(relevant) / 5,
            "recall_at_5": len(covered) / len(groups) if answerable else None,
            "returned_count": len(hits), "status": "scored"}


def validate_annotations(annotations, cases, source_sections):
    """Verify human provenance and exact source anchors before trusting reviewed labels."""
    require(annotations["contract_sha256"] == sha(CONTRACT), "Annotation contract mismatch.")
    normal = lambda text: re.sub(r"\s+", " ", text).strip()
    approved = set()
    for case in cases:
        item = annotations.get("cases", {}).get(case["id"], {})
        if item.get("status") != "approved":
            continue
        require(bool(item.get("reviewed_by")), "Approved annotation needs a real reviewer.")
        require(item["question"] == case["question"] and item["expected_answer"] == case["expected_answer"]
                and item["atomic_claims"] == case["atomic_claims"], "Approved golden values cannot be overwritten.")
        groups = item["required_evidence_groups"]
        covered_claims = set()
        for group in groups.values():
            claims = group["claim_indices"]
            require(bool(claims) and all(type(i) is int and 0 <= i < len(case["atomic_claims"]) for i in claims),
                    "Invalid claim-to-evidence mapping.")
            covered_claims.update(claims)
            require(bool(group["alternatives"]), "Evidence group has no supporting spans.")
            for span in group["alternatives"]:
                text = source_sections.get((span["doc_id"], span["section_key"]))
                require(text is not None and bool(span["quote"].strip())
                        and normal(span["quote"]) in normal(text), "Evidence span is not in its pinned source section.")
        if case["answerable"]:
            require(covered_claims == set(range(len(case["atomic_claims"]))), "Some required claims lack evidence.")
        else:
            absence = item["absence_review"]
            require(absence["status"] == "approved" and bool(absence["method_and_findings"])
                    and set(absence["checked_document_ids"]) == {key[0] for key in source_sections},
                    "No-answer cases need reviewed whole-corpus absence.")
        if case["id"] == "RAG-089":
            require(bool(item["rubric_decision"]), "RAG-089 needs an explicit owner rubric decision.")
        approved.add(case["id"])
    return approved


def validate_calibration(calibration, compatibility, *, trace_sha, contract_sha):
    require(compatibility.get("status") == "compatible", "Judge compatibility has not passed.")
    require(calibration.get("status") == "approved"
            and calibration.get("reviewed_by")
            and calibration.get("trace_sha256") == trace_sha
            and calibration.get("contract_sha256") == contract_sha
            and calibration.get("compatibility_sha256") == canonical_sha(compatibility)
            and bool(calibration.get("items")), "Independent calibration approval is missing or stale.")
    for item in calibration["items"]:
        require(item.get("human_correctness") in {"pass", "fail"}
                and item.get("human_grounding") in {"pass", "fail", "not_applicable"}
                and isinstance(item.get("judge_scores"), dict)
                and bool(item.get("disagreement_notes")), "Calibration item is incomplete.")
    require(bool(calibration.get("acceptance_rationale")),
            "Record the human decision about judge suitability, not an invented threshold.")
    scores_path = Path(calibration["score_path"])
    require(scores_path.is_file() and sha(scores_path) == calibration["score_sha256"],
            "Calibration scores changed or are unavailable.")
    scored = read_json(scores_path)
    require(scored["state"] == "completed" and scored["status"] == "calibration_only"
            and scored["trace_sha256"] == trace_sha and scored["contract_sha256"] == contract_sha,
            "Calibration scores do not match the reviewed trace.")
    scored_items = {r["id"]: r for r in scored["results"]}
    require(len(calibration["items"]) == len(scored_items)
            and {i["id"] for i in calibration["items"]} == set(scored_items), "Calibration cases changed.")
    for item in calibration["items"]:
        row = scored_items[item["id"]]
        require(row["scores"] == item["judge_scores"] and row["status"] == "completed"
                and all(v.get("status") != "judge_error" for v in row["details"].values()),
                "Calibration metrics failed or their scores changed.")


def compare_runs(before, after):
    for key in ("contract_sha256", "generator_fingerprint", "scoring_fingerprint"):
        require(before[key] == after[key], f"Incomparable runs: {key} changed.")
    left, right = ({r["id"]: r for r in run["results"]} for run in (before, after))
    require(set(left) == set(right), "Different question selections.")
    changes = []
    for case_id in sorted(left):
        a, b = left[case_id], right[case_id]
        metrics = {}
        for name in sorted(set(a["scores"]) | set(b["scores"])):
            x, y = a["scores"].get(name), b["scores"].get(name)
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                metrics[name] = {"change": "unavailable", "before": x, "after": y}
            else:
                delta = y - x
                metrics[name] = {"before": x, "after": y, "delta": delta,
                                 "change": "improved" if delta > 0 else "regressed" if delta < 0 else "unchanged"}
        performance = {}
        for name in ("retrieval_seconds", "end_to_end_seconds", "cpu_seconds", "rss_peak_sampled_bytes"):
            x, y = a.get("performance", {}).get(name), b.get("performance", {}).get(name)
            performance[name] = {"before": x, "after": y,
                                 "delta": y - x if x is not None and y is not None else None}
        changes.append({"id": case_id, "before_status": a["status"],
                        "after_status": b["status"], "metrics": metrics,
                        "performance": performance})
    return {"format": "rag-paired-comparison-v1", "cases": changes,
            "both_baselines_complete": bool(before.get("final_baseline") and after.get("final_baseline")),
            "same_reported_environment": before.get("environment") == after.get("environment"),
            "note": "Exact numeric deltas, not claims of statistical significance. Higher quality scores are better."}
