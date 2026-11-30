"""Deterministic checks: no network, model downloads or invented golden answers."""
from __future__ import annotations

import asyncio
import copy
import json
from unittest.mock import patch

import httpx
import pytest

from evals.framework import (
    CONTRACT, canonical_sha, compare_runs, load_contract, metric_key, quantiles,
    reviewed_retrieval, sha, validate_annotations, validate_calibration,
)
from evals.nim_judge import NIMJudge, RequestGate, provider_throttle
from evals.deepeval_eval import CitationAccuracy, CorrectRefusal, aggregate, semantic_metrics


HIT = {"source_id": "PUB-01", "text": "pinned support", "location": {"page": 1}}


def test_contract_public_validation_does_not_require_private_pdfs():
    _, cases, sources = load_contract(require_private=False)
    assert len(cases) == 100 and len(sources) == 20


def test_fixed_denominator_deduplicates_alternatives_and_rejects_unjudged():
    annotation = {"status": "approved", "reviewed_by": "test fixture reviewer",
                  "required_evidence_groups": {"g1": {}, "g2": {}},
                  "chunks": {metric_key(HIT): {"relevant": True, "evidence_groups": ["g1"]}}}
    result = reviewed_retrieval([HIT, HIT], annotation, answerable=True)
    assert result["precision_at_5"] == 2 / 5
    assert result["recall_at_5"] == 1 / 2
    assert reviewed_retrieval([HIT], annotation, answerable=False)["recall_at_5"] is None
    assert reviewed_retrieval([dict(HIT, text="unreviewed")], annotation, answerable=True)["status"] == "unjudged_chunk"
    assert reviewed_retrieval([HIT], None, answerable=True)["precision_at_5"] is None


def test_quantiles_and_missing_denominators():
    assert quantiles([])["p95"] is None
    assert quantiles(range(1, 101))["p95"] == 95
    assert aggregate([{"scores": {"a": 0.5}}, {"scores": {"a": None}}])["a"] == {
        "mean": 0.5, "scored": 1, "missing_or_not_applicable": 1, "attempted": 2,
        "status_counts": {"scored": 1, "unavailable": 1}}


def test_comparison_refuses_changed_contract_and_keeps_errors():
    a = {"contract_sha256": "c", "generator_fingerprint": "g", "scoring_fingerprint": "s",
         "results": [{"id": "RAG-001", "status": "error", "scores": {"a": None, "b": 0.2}}]}
    b = copy.deepcopy(a)
    b["results"][0] = {"id": "RAG-001", "status": "completed", "scores": {"a": 1.0, "b": 0.5}}
    row = compare_runs(a, b)["cases"][0]
    assert row["metrics"]["a"]["change"] == "unavailable"
    assert row["metrics"]["b"]["change"] == "improved"
    b["generator_fingerprint"] = "changed"
    with pytest.raises(ValueError, match="generator"):
        compare_runs(a, b)


def test_annotation_requires_claim_source_anchors_and_real_review():
    case = {"id": "RAG-001", "question": "fixture", "expected_answer": "fixture",
            "atomic_claims": ["fixture claim"], "answerable": True}
    item = {**case, "status": "approved", "reviewed_by": "fixture human",
            "required_evidence_groups": {"e1": {"claim_indices": [0],
                "alternatives": [{"doc_id": "d", "section_key": "s", "quote": "support"}]}}}
    annotations = {"contract_sha256": sha(CONTRACT), "cases": {"RAG-001": item}}
    assert validate_annotations(annotations, [case], {("d", "s"): "the support text"}) == {"RAG-001"}
    item["required_evidence_groups"]["e1"]["alternatives"][0]["quote"] = "invented"
    with pytest.raises(ValueError, match="pinned"):
        validate_annotations(annotations, [case], {("d", "s"): "the support text"})


def test_pending_calibration_cannot_unlock_full_scoring():
    with pytest.raises(ValueError, match="calibration"):
        validate_calibration({"status": "pending"}, {"status": "compatible"},
                             trace_sha="s", contract_sha="c")


def test_calibration_approval_is_bound_to_unchanged_completed_scores(tmp_path):
    from evals.run_rag import save_report
    proof = {"status": "compatible"}
    score_path = tmp_path / "calibration.json"
    scores = {"answer_correctness": 0.8}
    report = {"state": "completed", "status": "calibration_only",
              "trace_sha256": "s", "contract_sha256": "c",
              "results": [{"id": "fixture", "status": "completed", "scores": scores,
                           "details": {"correctness": {"status": "scored"}}}]}
    save_report(score_path, report, create=True)
    calibration = {"status": "approved", "reviewed_by": "fixture reviewer", "trace_sha256": "s",
                   "contract_sha256": "c", "compatibility_sha256": canonical_sha(proof),
                   "score_path": str(score_path), "score_sha256": sha(score_path),
                   "acceptance_rationale": "fixture decision, not an evaluation result",
                   "items": [{"id": "fixture", "human_correctness": "pass", "human_grounding": "pass",
                              "judge_scores": scores, "disagreement_notes": "fixture comparison"}]}
    validate_calibration(calibration, proof, trace_sha="s", contract_sha="c")
    score_path.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="scores changed"):
        validate_calibration(calibration, proof, trace_sha="s", contract_sha="c")


def fake_judge(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return NIMJudge("fixture-model", "fixture-key", client=client,
                    gate=RequestGate(clock=lambda: 100.0, wait=lambda _: None))


def response(payload, *, status=200):
    return httpx.Response(status, json=payload)


def test_judge_schema_sync_async_and_usage():
    def handler(request):
        body = json.loads(request.content)
        assert body["response_format"] == {"type": "json_object"}
        return response({"choices": [{"finish_reason": "stop",
                                      "message": {"content": '{"behavior":"refusal","reason":"fixture"}'}}],
                         "usage": {"prompt_tokens": 11, "completion_tokens": 4}})
    from evals.deepeval_eval import RefusalJudgment
    judge = fake_judge(handler)
    assert judge.generate("fixture", RefusalJudgment).behavior == "refusal"
    assert asyncio.run(judge.a_generate("fixture", RefusalJudgment)).behavior == "refusal"
    assert judge.calls[0]["usage"]["prompt_tokens"] == 11
    judge.close()


def test_judge_rate_limit_waits_and_preserves_attempts():
    replies = [httpx.Response(429, headers={"Retry-After": "91"}), response({
        "choices": [{"finish_reason": "stop", "message": {"content": "ok"}}]})]
    judge = fake_judge(lambda _: replies.pop(0))
    with patch("evals.nim_judge.sleep") as wait:
        assert judge.generate("fixture") == "ok"
    wait.assert_called_once_with(91)
    assert len(judge.calls) == 2 and judge.calls[0]["status"] == "retryable_error"
    judge.close()


@pytest.mark.parametrize("finish,text", [("length", "{}"), ("stop", "not JSON")])
def test_judge_never_converts_truncation_or_bad_schema_into_score(finish, text):
    from evals.deepeval_eval import RefusalJudgment
    judge = fake_judge(lambda _: response({"choices": [{"finish_reason": finish, "message": {"content": text}}]}))
    with pytest.raises(ValueError):
        judge.generate("fixture", RefusalJudgment)
    assert judge.calls[0]["status"] == "error" and len(judge.calls) == 1
    judge.close()


def test_gate_throttles_actual_calls():
    now = [0.0]
    waits = []
    def wait(delay):
        waits.append(delay)
        now[0] += delay
    gate = RequestGate(clock=lambda: now[0], wait=wait)
    gate.acquire()
    gate.acquire()
    gate.acquire()
    assert waits == [2.0, 2.0]


def test_ci_blocks_external_network_but_allows_windows_asyncio_loopback():
    import socket
    from unittest.mock import Mock
    from types import SimpleNamespace
    from evals.ci import local_only
    original = Mock(return_value=0)
    guarded = local_only(original)
    sock = SimpleNamespace(family=socket.AF_INET)
    assert guarded(sock, ("127.0.0.1", 12345)) == 0
    with pytest.raises(RuntimeError, match="External network"):
        guarded(sock, ("8.8.8.8", 443))
    assert original.call_count == 1


def test_generator_transport_waits_and_allows_slow_requests():
    import requests
    req = requests.Request("POST", "https://integrate.api.nvidia.com/v1/chat/completions").prepare()
    replies = [httpx.Response(429), httpx.Response(200)]
    with patch.object(requests.Session, "send", side_effect=replies) as send:
        with patch("evals.nim_judge.sleep") as wait:
            with provider_throttle(RequestGate(clock=lambda: 100, wait=lambda _: None)) as gate:
                assert requests.Session().send(req).status_code == 200
    wait.assert_called_once_with(60)
    assert send.call_args.kwargs["timeout"] == (10, 600)
    assert len(gate.calls) == 2


def test_custom_citation_metric_rejects_invalid_markers_and_refusal_distinction():
    from evals.deepeval_eval import CitationJudgment, RefusalJudgment
    from deepeval.test_case import LLMTestCase
    class Judge:
        def generate(self, prompt, schema):
            if schema is CitationJudgment:
                return schema(factual_claims=[{"claim": "fixture", "citation_numbers": [9],
                                               "supported_by_cited_excerpts": True, "reason": "fixture"}])
            return RefusalJudgment(behavior="refusal", reason="fixture")
    tc = LLMTestCase(input="fixture", actual_output="fixture [9]")
    citation = CitationAccuracy(Judge(), [{"n": 1, "text": "fixture"}])
    assert citation.measure(tc) == 0
    assert CorrectRefusal(Judge(), answerable=True).measure(tc) == 0
    assert CorrectRefusal(Judge(), answerable=False).measure(tc) == 1


def test_builtin_metrics_receive_explicit_custom_judge_and_sync_mode():
    contract, _, _ = load_contract(require_private=False)
    judge = fake_judge(lambda _: (_ for _ in ()).throw(AssertionError("No network in constructor")))
    metrics = semantic_metrics(judge, contract)
    assert len(metrics) == 4
    assert all(m.model is judge and not m.async_mode for m in metrics.values())
    judge.close()


def test_all_requested_deepeval_metrics_execute_with_schema_aware_mock_transport():
    from evals.deepeval_eval import score_case

    def handler(request):
        body = json.loads(request.content)
        schema = json.loads(body["messages"][0]["content"].split("without markdown:\n")[1])
        props = schema["properties"]
        if "truths" in props:
            output = {"truths": ["fixture support"]}
        elif "claims" in props:
            output = {"claims": (["fixture claim"] if props["claims"]["items"].get("type") == "string" else
                                 [{"index": 0, "supported": True, "reason": "fixture"}])}
        elif "verdicts" in props:
            output = {"verdicts": [{"verdict": "yes", "reason": "fixture"}]}
        elif "score" in props:
            output = {"score": 10, "reason": "fixture"}
        elif "factual_claims" in props:
            output = {"factual_claims": [{"claim": "fixture", "citation_numbers": [1],
                                         "supported_by_cited_excerpts": True, "reason": "fixture"}]}
        elif "behavior" in props:
            output = {"behavior": "answers_requested_fact", "reason": "fixture"}
        else:
            output = {"reason": "fixture"}
        return response({"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(output)}}]})
    contract, _, _ = load_contract(require_private=False)
    judge = fake_judge(handler)
    case = {"id": "fixture-only", "question": "fixture", "expected_answer": "fixture",
            "atomic_claims": ["fixture claim"], "answerable": True}
    result = {"status": "completed", "answer": "fixture [1]", "citations": [{"n": 1, **HIT}],
              "trace": {"ranked_hits": [HIT], "delivered_hits": [HIT]}}
    row = score_case(case, result, judge, contract)
    assert all(row["scores"][name] == 1 for name in
               ("answer_correctness", "faithfulness", "contextual_precision", "contextual_recall",
                "citation_accuracy", "non_false_refusal")), row
    assert row["scores"]["precision_at_5"] is None  # Mock judge cannot create human relevance labels.
    judge.close()
