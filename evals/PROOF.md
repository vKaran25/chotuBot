# Phase 2 retrieval results — what was measured and how to check it

These are retrieval measurements for chotuBot. No LLM judge was used, no answer
was graded, and the retriever was not changed.

## What was measured

For each of the 100 approved questions, the saved Phase 2 run recorded the top
five retrieved chunks. This evaluation re-reads those saved chunks and checks
whether they contain the reference evidence for that question.

| Metric | Unit | Value |
| --- | --- | ---: |
| Reference-match Precision@5 | retrieved chunks (denominator fixed at 5) | **23.64%** (104 / 440) |
| Reference-quote Recall@5 | distinct expected quotes, averaged per question | **76.80%** (142 / 188 pooled) |
| Retrieval latency | saved per-question timings | **9.94 ms p50 / 16.22 ms p95** |
| Index size | FAISS index on disk | **1.98 MiB** (2,076,739 bytes) |

- 100 questions: **88 answerable**, **12 unanswerable** (recall is N/A for these).
- 26 questions failed answer generation in the original run. Their retrieval was
  still scored, because retrieval happens before generation.

### Retriever under test

| Setting | Value |
| --- | --- |
| Retrieval type | dense only — **not hybrid**, no BM25, no fusion |
| Embedding model | `BAAI/bge-small-en-v1.5`, 384 dimensions, ONNX on CPU (fastembed 0.9.1) |
| Index | FAISS `IndexFlatIP` over L2-normalised vectors = exact cosine |
| Chunk size | 1,000 characters |
| Chunk overlap | 150 characters |
| Top-k | 5 |
| Similarity cutoff | 0.60 (uncalibrated placeholder, see `backend/app/rag/config.py`) |
| Reranker | none |
| OCR | none — text PDF, Markdown and TXT only |

### Corpus

20 frozen documents, identified by SHA-256 in `evals/contract.json`: public
technical material plus synthetic and fictional documents. The two added PDFs
(30 and 38 pages) stay local because their redistribution permission is
unverified.

## How to check the numbers

**1. Read the per-question results.** `evals/results/phase2-retrieval-public.json`
contains every question with its matched chunk count, covered quote count and
score. Verbatim evidence quotes are removed. You can re-add the totals:

- 104 matched chunks across 88 questions × 5 slots = 440 → 23.64%
- 142 covered quotes across 188 expected quotes → 75.53% pooled
- The headline 76.80% is the mean of the 88 per-question ratios

**2. Run the arithmetic tests.** No network, no model, no private files:

```powershell
python -m pytest evals/tests/test_retrieval_only.py -q
```

**3. Recompute from the saved trace** (needs the original PDFs):

```powershell
python -B -m evals.retrieval_eval ^
  --trace evals/reports/p2-live-instrumented-20261130.json ^
  --out evals/reports/rerun.json ^
  --public-out evals/results/rerun-public.json
```

**4. Verify the inputs have not changed:**

```powershell
python -B evals/run_rag.py check
python -B evals/validate_golden.py
```

## Pinned hashes

| Artifact | SHA-256 |
| --- | --- |
| `evals/datasets/golden_v2.jsonl` | `29279fd26e797f6cef5caef02190996019dfb6525da020e80b365ba2a86759ab` |
| `evals/annotations/retrieval-evidence-v2.json` | `ebee6b6b9e9240491bd5fb8d6b1af019c85dfd20c09a9114360b713977472c3d` |
| `evals/reports/p2-live-instrumented-20261130.json` (trace, local) | `ec74c2e499062e048c4f6a5a974b29fb00c30234640d3167288465874ca79223` |
| `evals/reports/p2-retrieval-only-20261201.json` (report, local) | `2ed645d420fa999f5946d72319c8b4bdf5108e83197743761c5e9834d17e9465` |
| `evals/results/phase2-retrieval-public.json` | `62bbc82dcb1ebab858cfee7eeaa97fab7d73704fb13b768e6cc55948b9c58c9e` |
| `evals/retrieval_eval.py` (metric code) | `6b19a78b0e3f55376aab64b01948460aaeff7456affe9d602161fc4f10050f4a` |

The contract file is deliberately **not** edited here: its hash is embedded in
the saved trace, so changing it would invalidate the Phase 2 baseline.

## Limitations

1. **This is not answer accuracy.** It only checks whether the expected text was
   retrieved.
2. **Matching is strict.** A chunk counts only if it contains a complete
   reference quote from the correct document and page (or line range). Accurate
   paraphrases and quotes split across chunk boundaries do not match, so
   precision is a lower bound.
3. **Some labels are provisional.** 62 questions use quotes from the approved
   dataset. 26 use source-verified draft excerpts that a human has not
   independently approved. Both groups are reported separately in the public
   file via `reference_status`.
4. **Full reproduction needs the original PDFs.** They are not published, so an
   outside reader can verify the arithmetic and the hashes but cannot redo the
   quote matching without obtaining the same documents.
5. **Latency and index size are reused** from the recorded run, not a new
   benchmark.

## Phase 3

Phase 3 will change retrieval. It will be measured with the same 20 documents,
the same 100 questions, the same evidence annotations and the same command, so
each per-question change is attributable to the retriever. Results will be
published after that run.
