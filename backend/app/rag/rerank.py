"""Bounded, lazy CPU cross-encoder with no remote-inference fallback."""
from __future__ import annotations

import os
import math
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path


class RerankerInputError(ValueError):
    code = "reranker_invalid_input"


class RerankerBusy(RuntimeError):
    code = "reranker_busy"


class RerankerUnavailable(RuntimeError):
    code = "reranker_unavailable"


class RerankerMalformedOutput(ValueError):
    code = "reranker_malformed_scores"


class LocalReranker:
    def __init__(self, cache_dir: Path, model_name: str, timeout: float = 30):
        self.cache_dir, self.model_name, self.timeout = Path(cache_dir), model_name, timeout
        self._model = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="local-rerank")
        self._lock = threading.Lock()
        self._pending = None

    def _score(self, query, hits):
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        from tokenizers import Tokenizer
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        if self._model is None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            try:
                self._model = TextCrossEncoder(model_name=self.model_name, cache_dir=str(self.cache_dir),
                                               providers=["CPUExecutionProvider"], cuda=False, threads=2)
            except Exception:
                raise RerankerUnavailable("local reranker unavailable") from None
        raw = self._model.model.tokenizer
        maximum = (raw.truncation or {}).get("max_length", 512)
        tokenizer = Tokenizer.from_str(raw.to_str())
        tokenizer.no_truncation()
        tokenizer.no_padding()
        texts = [h.retrieval_text for h in hits]
        # Fail visibly rather than silently truncate evidence or the question.
        if any(len(tokenizer.encode(query, text).ids) > maximum for text in texts):
            raise RerankerInputError("reranker input limit")
        try:
            return list(self._model.rerank(query, texts, batch_size=8))
        except Exception:
            raise RerankerUnavailable("local reranker inference failed") from None

    def score(self, query, hits):
        if not hits:
            return []
        if not isinstance(query, str) or not query.strip():
            raise RerankerInputError("a nonempty query is required")
        with self._lock:
            if self._pending is not None and not self._pending.done():
                raise RerankerBusy("reranker busy")
            # At most one in-flight task; timed-out requests never create an unbounded queue.
            future = self._pending = self._executor.submit(self._score, query, hits)
        scores = future.result(timeout=self.timeout)
        try:
            if len(scores) != len(hits) or any(isinstance(s, (bool, str)) or not math.isfinite(s) for s in scores):
                raise ValueError
            return [float(s) for s in scores]
        except (TypeError, ValueError, OverflowError):
            raise RerankerMalformedOutput("invalid reranker scores") from None

    def close(self):
        self._executor.shutdown(wait=False, cancel_futures=True)
