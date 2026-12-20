"""Hand-checkable ranking arithmetic and optional DeepEval adapters. No dataset loading."""
from __future__ import annotations

import math


def ranking_scores(retrieved: list[str], judgments: dict[str, float] | None, k: int = 5) -> dict:
    if k < 1:
        raise ValueError("k must be positive")
    if judgments is None:
        return {"status": "BLOCKED", "reason": "reviewed relevance judgments unavailable"}
    if any(not math.isfinite(v) or v < 0 for v in judgments.values()):
        raise ValueError("grades must be finite and nonnegative")
    # Unknown is not irrelevant. Do not produce a falsely definitive precision score.
    if any(cid not in judgments for cid in retrieved[:max(k, 10)]):
        return {"status": "BLOCKED", "reason": "unjudged retrieved evidence"}
    relevant = {cid for cid, grade in judgments.items() if grade > 0}
    seen = set()
    gains = []
    first = None
    covered = set()
    for rank, cid in enumerate(retrieved[:max(k, 10)], 1):
        grade = judgments[cid] if cid not in seen else 0
        seen.add(cid)
        gains.append(grade)
        if grade > 0:
            if first is None and rank <= 10:
                first = rank
            if rank <= k:
                covered.add(cid)
    ideal = sorted(judgments.values(), reverse=True)[:10]
    # Scale gains before exponentiation to avoid overflow for arbitrary reviewed grade scales.
    scale = max(ideal, default=0)
    gain = lambda grade: (2 ** (grade - scale) - 2 ** (-scale)) if grade > 0 else 0
    dcg = sum(gain(g) / math.log2(i + 2) for i, g in enumerate(gains[:10]))
    idcg = sum(gain(g) / math.log2(i + 2) for i, g in enumerate(ideal))
    return {"status": "scored", f"precision_at_{k}": len(covered) / k,
            f"recall_at_{k}": len(covered) / len(relevant) if relevant else None,
            "mrr_at_10": 1 / first if first is not None else (0.0 if relevant else None),
            "ndcg_at_10": dcg / idcg if idcg else None,
            "first_relevant_rank_at_10": first, "relevant_count": len(relevant),
            "returned_count": min(k, len(retrieved))}


def deferred_semantic_metrics() -> dict:
    return {"status": "BLOCKED", "reason": "owner deferred dataset and judge evaluation",
            "metrics": ["answer_semantic_similarity", "deepeval_contextual_precision", "faithfulness"]}


def deepeval_ranking_metric(metric_name: str, k: int = 5, *, graded: bool = False):
    """Opt-in adapter. Metadata below is an internal metric input, not a new golden-case schema."""
    import os
    os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "1"
    os.environ["DEEPEVAL_DISABLE_DOTENV"] = "1"
    os.environ["DEEPEVAL_FILE_SYSTEM"] = "READ_ONLY"
    from deepeval.metrics import BaseMetric

    valid = {f"precision_at_{k}", f"recall_at_{k}", "mrr_at_10", "ndcg_at_10"}
    if metric_name not in valid:
        raise ValueError("unknown ranking metric")

    class RankingMetric(BaseMetric):
        threshold = 0.0  # arithmetic smoke checks only; not a product acceptance gate
        evaluation_cost = 0
        async_mode = False

        @property
        def __name__(self):
            return metric_name

        def measure(self, test_case, *args, **kwargs):
            metadata = test_case.metadata or {}
            result = ranking_scores(metadata.get("retrieved_ids", []), metadata.get("judgments"), k)
            self.score = result.get(metric_name)
            if metric_name == "ndcg_at_10" and not graded:
                self.score = None
            self.reason = "BLOCKED" if self.score is None else "deterministic ranking arithmetic"
            self.success = self.score is not None
            return self.score

        async def a_measure(self, test_case, *args, **kwargs):
            return self.measure(test_case)

        def is_successful(self):
            return bool(getattr(self, "success", False))

    return RankingMetric()
