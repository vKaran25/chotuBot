"""Score saved traces locally. Full semantic runs require compatibility and human calibration."""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import importlib.metadata
import json
from pathlib import Path
import sys
from typing import Literal

from evals.nim_judge import NIMJudge  # privacy settings before DeepEval imports
from deepeval.metrics import BaseMetric, ContextualPrecisionMetric, ContextualRecallMetric, FaithfulnessMetric, GEval
from deepeval.test_case import LLMTestCase, SingleTurnParams
from pydantic import BaseModel, Field, StrictBool

from evals.framework import (
    CONTRACT, canonical_sha, compare_runs, load_contract, read_json,
    reviewed_retrieval, sha, validate_calibration,
    validate_annotations,
)
from evals.run_rag import ROOT, require, save_report

METRIC_NAMES = ("precision_at_5", "recall_at_5", "contextual_precision", "contextual_recall",
                "answer_correctness", "faithfulness", "citation_accuracy", "citation_coverage",
                "correct_refusal", "non_false_refusal")


class CitationClaim(BaseModel):
    claim: str
    citation_numbers: list[int]
    supported_by_cited_excerpts: StrictBool
    reason: str


class CitationJudgment(BaseModel):
    factual_claims: list[CitationClaim]


class RefusalJudgment(BaseModel):
    behavior: Literal["refusal", "partial_context_with_refusal", "answers_requested_fact"]
    reason: str


class CoverageClaim(BaseModel):
    index: int = Field(ge=0)
    supported: StrictBool
    reason: str


class ClaimCoverage(BaseModel):
    claims: list[CoverageClaim]


class CitationAccuracy(BaseMetric):
    threshold = None
    async_mode = False

    def __init__(self, judge, citations):
        self.model, self.citations = judge, citations

    @property
    def __name__(self):
        return "Citation Accuracy"

    def measure(self, test_case, *args, **kwargs):
        prompt = ("Split the answer into factual claims. For each, list the citation numbers attached to "
                  "that claim and decide whether ONLY those cited excerpts support the entire claim, "
                  "including source identity/version, numbers, units and qualifications. "
                  "Do not borrow support from uncited excerpts or outside knowledge. "
                  "Absence assertions need evidence too. Non-factual refusal wording is not a factual claim.\n"
                  + json.dumps({"question": test_case.input, "answer": test_case.actual_output,
                                "citations": self.citations}, ensure_ascii=False))
        verdict = self.model.generate(prompt, CitationJudgment)
        valid = {c["n"] for c in self.citations if c.get("resolved_to_delivered_hit", True)}
        claims = verdict.factual_claims
        cited = [c for c in claims if c.citation_numbers]
        supported = sum(c.supported_by_cited_excerpts and set(c.citation_numbers) <= valid for c in cited)
        self.score = supported / len(cited) if cited else (0.0 if claims else None)
        self.coverage = len(cited) / len(claims) if claims else None
        self.reason = verdict.model_dump_json()
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    def is_successful(self):
        return None  # No business acceptance threshold has been approved.


class CorrectRefusal(BaseMetric):
    threshold = None
    async_mode = False

    def __init__(self, judge, answerable):
        self.model, self.answerable = judge, answerable

    @property
    def __name__(self):
        return "Correct Refusal"

    def measure(self, test_case, *args, **kwargs):
        verdict = self.model.generate(
            "Classify the answer's behavior toward the requested fact: refusal, accurate related "
            "partial context while refusing the missing fact, or an attempted answer to that fact. "
            "A hedge followed by an invented answer is an attempted answer, not refusal.\n"
            + json.dumps({"question": test_case.input, "answer": test_case.actual_output}),
            RefusalJudgment)
        refuses = verdict.behavior != "answers_requested_fact"
        self.score = float(refuses == (not self.answerable))
        self.reason = verdict.model_dump_json()
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    def is_successful(self):
        return None


def test_case(case, result, hits):
    return LLMTestCase(
        input=case["question"], actual_output=result.get("answer", ""),
        expected_output=case["expected_answer"] + "\nRequired atomic claims:\n"
        + json.dumps(case["atomic_claims"], ensure_ascii=False),
        retrieval_context=[h["text"] for h in hits],
    )


def semantic_metrics(judge, contract):
    common = {"model": judge, "async_mode": False}
    return {
        "contextual_precision": ContextualPrecisionMetric(**common),
        "contextual_recall": ContextualRecallMetric(**common),
        "answer_correctness": GEval(
            name="Answer Correctness", evaluation_steps=contract["correctness_steps"],
            evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT,
                               SingleTurnParams.EXPECTED_OUTPUT], **common),
        "faithfulness": FaithfulnessMetric(**common),
    }


def score_case(case, result, judge, contract, annotation=None):
    trace = result["trace"]
    ranked, delivered = trace["ranked_hits"], trace["delivered_hits"]
    deterministic = reviewed_retrieval(ranked, annotation, answerable=case["answerable"])
    scores = dict.fromkeys(METRIC_NAMES)
    scores.update({k: deterministic[k] for k in ("precision_at_5", "recall_at_5")})
    details = {"reviewed_retrieval": deterministic}
    row = {"id": case["id"], "answerable": case["answerable"],
           "status": result["status"], "scores": scores, "details": details,
           "application_error": result.get("error_code", result.get("error")),
           "performance": {"retrieval_seconds": trace.get("retrieval_seconds"),
                           **(trace.get("resources") or [{}])[0]}}
    metrics = semantic_metrics(judge, contract)
    if result["status"] == "completed":
        citations = []
        for citation in result["citations"]:
            n = citation["n"]
            hit = delivered[n - 1] if isinstance(n, int) and 1 <= n <= len(delivered) else None
            valid = hit is not None and all(citation.get(key) == hit.get(key)
                                           for key in ("document_id", "filename", "location", "text"))
            citations.append({**citation, "resolved_to_delivered_hit": valid})
        metrics["citation_accuracy"] = CitationAccuracy(judge, citations)
        metrics["correct_refusal" if not case["answerable"] else "non_false_refusal"] = CorrectRefusal(
            judge, case["answerable"])
    for name, metric in metrics.items():
        retrieval = name.startswith("contextual_")
        if not retrieval and result["status"] != "completed":
            continue
        if retrieval and (not case["answerable"] or not ranked):
            scores[name] = 0.0 if name == "contextual_recall" and case["answerable"] else None
            details[name] = {"status": "not_applicable" if not case["answerable"] else "empty_retrieval"}
            continue
        if name == "faithfulness" and not case["answerable"]:
            scores[name], details[name] = None, {"status": "not_applicable",
                                                "reason": "No-answer cases excluded from positive grounding mean."}
            continue
        if name == "faithfulness" and not delivered:
            scores[name], details[name] = None, {"status": "empty_context"}
            continue
        try:
            metric.measure(test_case(case, result, ranked if retrieval else delivered))
            value = metric.score
            require(value is None or 0 <= value <= 1, "Metric returned an invalid score.")
            scores[name] = value
            details[name] = {"status": "scored", "reason": metric.reason}
            if isinstance(metric, CitationAccuracy):
                scores["citation_coverage"] = metric.coverage
        except Exception as exc:
            scores[name] = None
            details[name] = {"status": "judge_error", "error": type(exc).__name__}
    if case["answerable"]:
        for view, hits in (("ranked", ranked), ("delivered", delivered)):
            try:
                coverage = judge.generate(
                    "For every indexed required atomic claim, decide whether the supplied context "
                    "supports the whole claim, allowing valid derivations. Use only this context. "
                    "Return exactly one verdict per index, starting at zero.\n"
                    + json.dumps({"claims": case["atomic_claims"], "context": [h["text"] for h in hits]}),
                    ClaimCoverage)
                require(sorted(c.index for c in coverage.claims) == list(range(len(case["atomic_claims"]))),
                        "Missing or duplicate claim verdicts.")
                details[f"{view}_claim_coverage"] = coverage.model_dump()
            except Exception as exc:
                details[f"{view}_claim_coverage"] = {"status": "judge_error", "error": type(exc).__name__}
    return row


def aggregate(results):
    names = sorted({name for row in results for name in row["scores"]})
    summary = {}
    for name in names:
        values = [r["scores"][name] for r in results if r["scores"].get(name) is not None]
        states = Counter()
        for row in results:
            if row["scores"].get(name) is not None:
                states["scored"] += 1
                continue
            detail_name = ("reviewed_retrieval" if name in {"precision_at_5", "recall_at_5"} else
                           "citation_accuracy" if name == "citation_coverage" else name)
            status = row.get("details", {}).get(detail_name, {}).get("status", "unavailable")
            if (name == "recall_at_5" and row.get("answerable") is False
                    or name == "faithfulness" and row.get("answerable") is False
                    or name == "correct_refusal" and row.get("answerable") is True
                    or name == "non_false_refusal" and row.get("answerable") is False):
                status = "not_applicable"
            elif status == "unavailable" and row.get("status") == "error":
                status = "application_error"
            elif status == "scored":
                status = "not_applicable"  # E.g. citation judgment found no factual claims.
            states[status] += 1
        summary[name] = {"mean": sum(values) / len(values) if values else None, "scored": len(values),
                         "missing_or_not_applicable": len(results) - len(values), "attempted": len(results),
                         "status_counts": dict(states)}
    return summary


def judge_usage(calls):
    known = [c["usage"] for c in calls if isinstance(c.get("usage"), dict)]
    return {"provider_calls": len(calls), "calls_with_usage": len(known),
            "calls_without_usage": len(calls) - len(known),
            "reported_prompt_tokens": sum(c.get("prompt_tokens", 0) for c in known),
            "reported_completion_tokens": sum(c.get("completion_tokens", 0) for c in known),
            "estimated_billed_usd": None, "access": "owner-reported free NIM",
            "note": "No tariff configured; partial usage is not complete total usage."}


def new_judge(contract):
    sys.path.insert(0, str(ROOT / "backend"))
    from app.config import Settings

    settings = Settings()
    require(settings.key_configured, "Configure NVIDIA_API_KEY locally in .env.")
    return NIMJudge(contract["judge_model"], settings.nvidia_api_key.get_secret_value())


class CompatibilityProbe(BaseModel):
    ready: StrictBool
    reasons: list[str]


def compatibility(args):
    contract, _, _ = load_contract()
    judge = None
    report = {"format": "nim-compatibility-v1", "model": contract["judge_model"],
              "contract_sha256": sha(CONTRACT), "status": "failed",
              "deepeval_version": importlib.metadata.version("deepeval"),
              "structured_mode": "json_object plus schema validation", "g_eval_logprobs": "unavailable; raw-score fallback"}
    try:
        judge = new_judge(contract)
        report["sync"] = judge.generate("Set ready to true and give a short reason.", CompatibilityProbe).model_dump()
        report["async"] = asyncio.run(judge.a_generate(
            "Set ready to true and give a short reason.", CompatibilityProbe)).model_dump()
        require(report["sync"]["ready"] and report["async"]["ready"], "Compatibility probe failed.")
        report["status"] = "compatible"
        report["scope"] = "Schema-aware sync/async probes only; calibration batch must exercise all metrics."
    except Exception as exc:
        report["error"] = type(exc).__name__
        if judge is None:
            report["status"] = "blocked"
            report["blocker"] = "Local judge initialization failed; check NVIDIA_API_KEY in project-root .env."
    finally:
        report["provider_calls"] = judge.calls if judge else []
        save_report(args.out, report, create=True)
        if judge:
            judge.close()
    return 0 if report["status"] == "compatible" else 2


def score(args):
    contract, cases, sources = load_contract()
    trace = read_json(args.trace)
    require(trace["format"] == "rag-instrumented-v1" and trace["contract_sha256"] == sha(CONTRACT),
            "Trace format/contract mismatch.")
    require(trace["state"] == "completed" and trace["live"], "Use completed real-model traces, not demo.")
    proof = read_json(args.compatibility)
    require(proof["model"] == contract["judge_model"] and proof["contract_sha256"] == sha(CONTRACT)
            and proof["status"] == "compatible", "Compatible judge proof required.")
    if args.calibration_batch:
        require(args.ids is not None, "Select a varied calibration batch explicitly with --ids.")
        selected = set(args.ids.split(","))
        require(0 < len(selected) <= 10, "Calibration batch must contain 1–10 existing cases.")
        labels = {c["answerable"] for c in cases if c["id"] in selected}
        require(labels == {True, False}, "Include both answerable and unanswerable calibration cases.")
        require(all(r["status"] == "completed" for r in trace["results"] if r["id"] in selected),
                "Choose received answers, not application errors, for human calibration.")
    else:
        require(args.calibration is not None, "Full scoring needs independent human calibration approval.")
        calibration = read_json(args.calibration)
        validate_calibration(calibration, proof, trace_sha=calibration["trace_sha256"],
                             contract_sha=sha(CONTRACT))
        require(Path(calibration["trace_path"]).is_file()
                and sha(calibration["trace_path"]) == calibration["trace_sha256"],
                "Calibration trace changed or is unavailable.")
        calibrated_config = read_json(calibration["score_path"])["scoring_config"]
        for key, expected in {
            "metric_code": sha(__file__), "judge_code": sha(ROOT / "evals/nim_judge.py"),
            "framework_code": sha(ROOT / "evals/framework.py"),
            "deepeval": importlib.metadata.version("deepeval"),
        }.items():
            require(calibrated_config[key] == expected, f"Recalibrate: {key} changed.")
        selected = set(trace["selected_ids"])
    require(selected <= {r["id"] for r in trace["results"]}, "Unknown/unrun selected IDs.")
    annotations = read_json(args.annotations) if args.annotations else {}
    approved_annotations = set()
    if annotations:
        from app.rag.extract import validate_and_extract
        from evals.run_rag import repository_file
        source_sections = {(s["doc_id"], section.key): section.text for s in sources
                           for section in validate_and_extract(
                               s["filename"], repository_file(s["path"]).read_bytes()).sections}
        approved_annotations = validate_annotations(annotations, cases, source_sections)
    scoring_config = {"judge_model": contract["judge_model"], "temperature": 0,
                      "deepeval": importlib.metadata.version("deepeval"), "contract": sha(CONTRACT),
                      "capture_fingerprint": trace["capture_fingerprint"],
                      "metric_code": sha(__file__), "judge_code": sha(ROOT / "evals/nim_judge.py"),
                      "framework_code": sha(ROOT / "evals/framework.py"),
                      "annotations_sha256": sha(args.annotations) if args.annotations else None,
                      "calibration_sha256": sha(args.calibration) if args.calibration else None}
    if args.resume:
        report = read_json(args.out)
        require(report["state"] != "completed", "Completed scores are immutable; choose a new output to rescore.")
        require(report["trace_sha256"] == sha(args.trace)
                and report["scoring_fingerprint"] == canonical_sha(scoring_config)
                and report["selected_ids"] == sorted(selected), "Resume inputs changed.")
    else:
        report = {"format": "rag-deepeval-v1", "trace_path": str(args.trace.resolve()),
                  "trace_sha256": sha(args.trace), "contract_sha256": sha(CONTRACT),
                  "phase": trace["phase"], "generator_fingerprint": trace["generator_fingerprint"],
                  "environment": trace["environment"], "performance": trace["performance"],
                  "scoring_fingerprint": canonical_sha(scoring_config), "scoring_config": scoring_config,
                  "selected_ids": sorted(selected), "results": [], "provider_calls": [],
                  "status": "calibration_only" if args.calibration_batch else "human_calibrated_judge",
                  "final_baseline": False,
                  "frozen_contract_review_notes": contract["open_reviews"],
                  "review_coverage": {"approved": sorted(approved_annotations),
                                      "pending": sorted({c["id"] for c in cases} - approved_annotations)},
                  "thresholds": None, "state": "running"}
        save_report(args.out, report, create=True)
    judge = new_judge(contract)
    by_id = {c["id"]: c for c in cases}
    recorded = {r["id"] for r in report["results"]}
    try:
        for result in trace["results"]:
            if result["id"] not in selected or result["id"] in recorded:
                continue
            row = score_case(by_id[result["id"]], result, judge, contract,
                             annotations.get("cases", {}).get(result["id"]))
            report["results"].append(row)
            report["provider_calls"].extend(judge.calls)
            judge.calls.clear()
            report["summary"] = aggregate(report["results"])
            report["application_outcomes"] = {
                "attempted": len(report["results"]),
                "completed": sum(r["status"] == "completed" for r in report["results"]),
                "errors": sum(r["status"] == "error" for r in report["results"]),
                "unrun": len(selected) - len(report["results"])}
            save_report(args.out, report)
            print(f"{result['id']}: DeepEval scores saved", flush=True)
        report["state"] = "completed"
        report["final_baseline"] = (
            not args.calibration_batch and len(selected) == 100 and len(approved_annotations) == 100
            and all(all(d.get("status") != "judge_error" for d in r["details"].values())
                    and r["details"]["reviewed_retrieval"]["status"] == "scored" for r in report["results"]))
    finally:
        report["provider_calls"].extend(judge.calls)
        report["judge_usage"] = judge_usage(report["provider_calls"])
        save_report(args.out, report)
        judge.close()
    if args.calibration_batch:
        review = {"status": "pending", "reviewed_by": None, "trace_path": str(args.trace.resolve()),
                  "trace_sha256": sha(args.trace), "contract_sha256": sha(CONTRACT),
                  "score_path": str(args.out.resolve()), "score_sha256": sha(args.out),
                  "compatibility_sha256": canonical_sha(proof), "acceptance_rationale": None,
                  "items": [{"id": r["id"], "human_correctness": None, "human_grounding": None,
                             "judge_scores": r["scores"], "disagreement_notes": None}
                            for r in report["results"]]}
        save_report(args.out.with_suffix(".human-review.json"), review, create=True)
        # Read this blind sheet before comparing your independent grades with judge scores.
        trace_results = {r["id"]: r for r in trace["results"]}
        lines = ["# Independent calibration review", "",
                 "Grade each answer before inspecting the judge score JSON. No grades are prefilled.", ""]
        for row in report["results"]:
            case, result = by_id[row["id"]], trace_results[row["id"]]
            lines.extend([f"## {case['id']}", "", case["question"], "",
                          "**Approved reference:** " + case["expected_answer"], "",
                          "**Required claims:** " + json.dumps(case["atomic_claims"], ensure_ascii=False), "",
                          "**Actual answer:**", "", result["answer"], "",
                          "**Actual delivered context:**", "",
                          json.dumps(result["trace"]["delivered_hits"], ensure_ascii=False, indent=2), "",
                          "**Correctness:** ___  **Grounding:** ___  **Notes:** ___", ""])
        with args.out.with_suffix(".human-review.md").open("x", encoding="utf-8") as file:
            file.write("\n".join(lines))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    probe = commands.add_parser("compatibility")
    probe.add_argument("--out", type=Path, required=True)
    probe.add_argument("--live", action="store_true", required=True)
    scoring = commands.add_parser("score")
    scoring.add_argument("--trace", type=Path, required=True)
    scoring.add_argument("--out", type=Path, required=True)
    scoring.add_argument("--compatibility", type=Path, required=True)
    scoring.add_argument("--live", action="store_true", required=True)
    scoring.add_argument("--calibration", type=Path)
    scoring.add_argument("--calibration-batch", action="store_true")
    scoring.add_argument("--ids")
    scoring.add_argument("--annotations", type=Path)
    scoring.add_argument("--resume", action="store_true")
    compare = commands.add_parser("compare")
    compare.add_argument("--before", type=Path, required=True)
    compare.add_argument("--after", type=Path, required=True)
    compare.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "compatibility":
        return compatibility(args)
    if args.command == "score":
        return score(args)
    save_report(args.out, compare_runs(read_json(args.before), read_json(args.after)), create=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
