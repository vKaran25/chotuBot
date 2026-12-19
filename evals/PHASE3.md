# Phase 3 — implementation and synthetic verification

**Held-out datasets, annotations, private originals and private traces remain untouched.**
No golden or judge run is part of the commands below. Phase 3 quality acceptance is pending.

## Runtime

The default is token/structure-aware chunking with hybrid retrieval + CPU-local reranking.
Existing `python -m app`, document/chat APIs and citation formatting remain in place.
Configuration uses the existing environment mechanism; never put credentials in reports.

| Variable | Default | Purpose |
|---|---|---|
| `CHOTU_CHUNKER` | `structured` | `structured` or frozen `legacy` character chunking |
| `CHOTU_CHUNK_TOKENS` | `256` | Total token budget, including heading context |
| `CHOTU_OVERLAP_TOKENS` | `32` | Maximum overlap target; boundaries can reduce it |
| `CHOTU_RETRIEVAL_STRATEGY` | `hybrid_rerank` | `dense`, `lexical`, `hybrid`, `hybrid_rerank` |
| `CHOTU_CANDIDATE_K` | `20` | Bounded candidates per channel and before reranking |
| `CHOTU_FUSION` | `rrf` | `rrf` or `weighted` |
| `CHOTU_RRF_CONSTANT` | `60` | RRF constant |
| `CHOTU_DENSE_WEIGHT` | `0.5` | Weighted fusion only |
| `CHOTU_RERANKER_MODEL` | `Xenova/ms-marco-MiniLM-L-6-v2` | Also supports `Xenova/ms-marco-MiniLM-L-12-v2` |
| `CHOTU_RERANK_TIMEOUT` | `30` | Maximum seconds waiting for the bounded worker |
| `CHOTU_RERANK_MIN_SCORE` | `0` | Provisional raw-logit evidence cutoff, not probability |
| `CHOTU_BGE_QUERY_INSTRUCTION` | `false` | Opt-in query-instruction candidate; not adopted without evaluation |
| `CHOTU_DISABLE_DOTENV` | unset | Set `1` to prevent reading `.env` entirely |

All quality-sensitive defaults are provisional until the owner's later held-out evaluation.
Default provider/model selection is unchanged. Reranking/embedding inference stays local;
the answer model follows the existing workspace sharing-consent policy.

### Rollback and reindex

Set **both** `CHOTU_CHUNKER=legacy` and `CHOTU_RETRIEVAL_STRATEGY=dense` for the old behavior.
Switching chunking versions rebuilds incompatible workspace chunks on the next permitted document
query. Originals and the database are preserved. Reprocessing fails safely if an original is missing
or changed. Existing citation excerpts survive re-chunking, and are cleared on document deletion.

Reranker unavailability logs a reason code and uses hybrid results. Reports include typed scores,
original channel ranks and fallback state. A timeout does not forcibly kill native model work;
one worker prevents repeated requests from building an unbounded inference queue.

### Chunking baseline and source checks (D01)

`backend/tests/test_p3_chunking.py` freezes the old `v1` character windows in memory.
Run the tests below without pointing either configuration at a real workspace: changing
the live configuration can replace its active index. The baseline takes at most 1,000
characters, preferring a paragraph, then a sentence, line or word break in the latter
half. It trims edge whitespace and starts up to 150 characters back, advancing to a
word boundary. A 1,001-character uninterrupted word yields a one-character tail.
The paragraph fixture yields section-relative half-open spans `[0,679)` and `[532,1201)`.
The test pins both IDs for document `baseline`, section `all`. IDs identify positions
under a document and index version; they do not prove equivalence across versions.

For the provisional structured policy in ADR 0004, count the complete embedding input
with the cloned, untruncated BGE tokenizer (256 tokens including up to 32 heading tokens).
The synthetic word tokenizer is a deterministic check only. Source overlap is at most
32 tokens at these settings and can shrink at word boundaries. A 257-word plain fixture
balances into two spans with the requested overlap. Small independent sections may
remain short. Check every non-whitespace character against the extracted section,
including Unicode, formulas, numeric subscripts, long words and fenced code. Heading
context is separate from quotes. TXT/Markdown lines are one-based after newline
normalization; Markdown retains its heading path. PDF pages stay separate, including
repeated headers and gaps in page numbering. These tests cannot verify visual reading
order, image-only text, multi-column layout, or recovery of a table from a PDF.

Observed on `edge_documents()` with cached BGE: legacy vs structured chunk counts
were Markdown 4 vs 5, TXT 4 vs 5 and extracted PDF sections 4 vs 3. The Markdown
heading produced `[0,386)` followed by `[131,386)` in section `s1`: the latter
adds no source text. Recheck this overlap case in D04 before changing boundaries
or index identity. Counts describe these fixtures only; no retrieval gain is inferred.

## Ordinary/synthetic checks

Run from the repository root using the application environment:

```powershell
.\.venv\Scripts\python.exe -B -m evals.phase3_checks
cd frontend
npm test
npm run typecheck
npm run build
```

The Python command explicitly disables dotenv, uses dummy credentials/hash embeddings, blocks
external connections, excludes `backend/tests/test_evals.py`, and never collects the golden tests.
Earlier regression tests use the explicit legacy configuration; new P3 tests explicitly select
structured/hybrid/reranking and inject deterministic reranker outputs.

## Synthetic comparison report

```powershell
.\.venv\Scripts\python.exe -B -m evals.phase3_smoke
```

Only built-in synthetic documents/questions are supported. There is no dataset-input option.
This compares legacy dense, structured dense, lexical, both hybrid fusion methods and hybrid+rerank. Without
`--real-models`, hash embeddings are used and reranker unavailability is deliberately exercised,
not counted as a successful reranking benchmark.

To verify real **local** models on exactly those synthetic documents:

```powershell
.\.venv\Scripts\python.exe -B -m evals.phase3_smoke --real-models
```

This permits public model downloads into `.p3-work/models`, but no cloud inference or judge call.
Cold model loading/download time is included in the reported timing and must not be described as
steady-state query latency. Synthetic timings are not a corpus-level performance SLA.

Optional storage comparison:

```powershell
.\.venv\Scripts\python.exe -m pip install -r evals/experiments/phase3-storage-requirements.txt
.\.venv\Scripts\python.exe -B -m evals.phase3_smoke --real-models --storage
```

Qdrant runs in local mode, not as a server. The smoke uses identical synthetic vectors and queries.
Both candidates retain the same authoritative SQLite source data; total disk figures add those
shared SQLite bytes to each candidate index. Memory comparison is explicitly unavailable because
the candidates run in one process. This does not establish a full-corpus storage winner.

The real-model smoke also records L6/L12 reranker timings on the same candidate passages, a BGE
query-instruction candidate, and FTS5 versus optional in-memory `rank_bm25`. No relevance labels or
expected answers are created. These operational comparisons do not select a quality winner.

## Isolated DeepEval arithmetic checks

Do not install DeepEval into the current application environment: its click constraint conflicts
with the installed huggingface-hub. Use a separate project-local venv:

```powershell
.\.venv\Scripts\python.exe -m venv .p3-work/eval-venv
.\.p3-work\eval-venv\Scripts\python.exe -m pip install -r evals/requirements.txt
$env:DEEPEVAL_DISABLE_DOTENV='1'
$env:DEEPEVAL_TELEMETRY_OPT_OUT='1'
$env:DEEPEVAL_FILE_SYSTEM='READ_ONLY'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
.\.p3-work\eval-venv\Scripts\python.exe -B -m pytest evals/tests/test_phase3_metrics.py -q
```

These are tiny, hand-computable metric-unit examples, not a golden dataset. They verify
Precision@k, Recall@k, MRR@10, conditional graded nDCG@10 and a keyless DeepEval adapter.
Missing/unjudged labels are BLOCKED. No-answer recall/ranking metrics are N/A, not invented scores.
Semantic similarity, Contextual Precision, faithfulness and final acceptance remain deferred.

The legacy evaluation commands and labels are preserved. Capture configuration now explicitly
selects the legacy pipeline for `--phase p2` and the new pipeline for `--phase p3`; neither command
has been executed as part of implementation. Re-chunked evidence will require later reviewed
source/span alignment rather than assuming unchanged chunk IDs.
