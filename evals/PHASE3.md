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
| `CHOTU_RERANK_MIN_SCORE` | `0` | Raw-logit cutoff applied to the window support score under `windows` |
| `CHOTU_SUPPORT_POLICY` | unset → `windows` on `hybrid_rerank`, `cutoff` otherwise | `windows` or `cutoff`; explicit value overrides the strategy-based default |
| `CHOTU_BGE_QUERY_INSTRUCTION` | `false` | Opt-in query-instruction candidate; not adopted without evaluation |
| `CHOTU_DISABLE_DOTENV` | unset | Set `1` to prevent reading `.env` entirely |

All quality-sensitive defaults are provisional until the owner's later held-out evaluation.
Default provider/model selection is unchanged. Reranking/embedding inference stays local;
the answer model follows the existing workspace sharing-consent policy.

### Rollback and reindex

Set **both** `CHOTU_CHUNKER=legacy` and `CHOTU_RETRIEVAL_STRATEGY=dense` for the old behavior;
`dense` resolves to `cutoff` automatically. To roll back only the window support policy on the
default `hybrid_rerank` path, set `CHOTU_SUPPORT_POLICY=cutoff`.
Switching chunking versions rebuilds incompatible workspace chunks on the next permitted document
query. Originals and the database are preserved. Reprocessing fails safely if an original is missing
or changed. Existing citation excerpts survive re-chunking, and are cleared on document deletion.

Under the shipped `windows` policy a reranker failure fails closed with 503 `support_unavailable`;
never an unchecked hybrid answer. Under the `cutoff` rollback, reranker unavailability logs a reason
code and uses hybrid results. Reports include typed scores, original channel ranks and fallback state.
A timeout does not forcibly kill native model work; one worker prevents repeated requests from
building an unbounded inference queue.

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
adds no source text. This records the original D01 behavior, not the current
chunk count. The D04 boundary correction below removes this redundant span.
Counts describe these fixtures only; no retrieval gain is inferred.

### Extraction coverage (D02)

PDF upload, listing and reindex responses now include additive `extraction` metadata:
total/text-bearing page counts, inclusive `[first,last]` no-text and failed-page
ranges, warning codes, and an explicit text-layer/layout limitation. Missing legacy
metadata is `null` (unknown), not inferred from chunk count; reindex refreshes it.
Local inventory reports coverage without a provider call. Readable pages retain
their original numbers when another page fails. Parser exception text is never
returned or persisted. PDFs with no readable text are rejected.

The existing 10 MB input limit is tested before embedding. After the measurement
and owner approval below, 300 PDF pages, 2,000,000 extracted characters and 5,000
chunks per document are also enforced (413 `document_limit_exceeded`). PDF page
counts are checked before extracting page text, characters cumulatively before
chunking, and chunk counts before embedding. Exact-boundary/recovery tests cover
both chunkers. The later resource-isolation implementation below adds hard child
time/memory/output bounds; cross-platform/final qualification remains separate.

Verification: five new generated-input tests; cumulative offline runner:
288 passed, 4 opt-in skips, 2 existing provider warnings. An initial direct run of
the P2 API tests used the wrong default configuration and failed two legacy-policy
assertions; the documented runner sets legacy/dense for those tests and passed.

### Duplicate handling and boundary correction (D03 / partial D04)

Same-workspace byte-identical uploads are rejected with the existing 409 response
and document ID before extraction. Filename/type and the 10 MB bound are checked
first. The lock-protected check and transactional uniqueness remain authoritative.
Two simultaneous first uploads may both extract, but only one embeds and commits.
Other workspaces remain independent. Each file still uses its own request; failed
storage removes its original and does not undo earlier successful requests.

Structured boundaries now exclude block endpoints containing only prior overlap.
Every emitted chunk contributes new source text. If substring retokenization or
tail balancing prevents forward progress, retry without overlap. Version identity
uses `structured-v3` instead of `structured-v2`; compatible settings alone are not
enough to reuse previous structured chunks. The outer `v2-` index-version format
and legacy `v1` policy remain unchanged. Existing staged workspace replacement and
citation snapshots handle rebuilding; originals are required. No owner data was
reindexed. PDF heading inference and neighboring-span policy remain pending.

Verification after these changes: 293 offline tests passed, 4 opt-in skips and
2 existing warnings; 22 focused checks passed with the cached BGE tokenizer and
CPU reranker. Synthetic tests include automatic workspace migration and metadata
refresh, concurrent duplicates, failed-request cleanup and retry after restart.

### Preliminary resource measurements (D02; not I01 qualification)

Owner authorized generated-input profiling before selecting limits. Run:

```powershell
$env:CHOTU_DISABLE_DOTENV="1"
$env:HF_HUB_OFFLINE="1"
$env:HF_HUB_DISABLE_TELEMETRY="1"
$env:HF_HUB_DISABLE_IMPLICIT_TOKEN="1"
$env:HF_HOME="A:\chotuBot\.p3-work\hf-home"
.\.venv\Scripts\python.exe -B -m evals.experiments.phase3_ingestion --cached-tokenizer --repetitions 3 --output .p3-work/ingestion-profile.json
```

2026-12-19, Windows 10 build 19045, Python 3.13.5, AMD64 Family 23 Model 113,
6 logical CPUs. BGE tokenizer preloaded in 0.84 s. Each generated page has 48
visible ASCII lines of numbered AVL exercise text, without compressed streams,
images, malformed structures or complex layouts. Three non-traced timing samples;
separate traced-allocation run for each size:

| Pages | Input bytes | Extracted characters | Chunks | Median extraction + chunking | Sample range | Python traced peak |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 4,534 | 3,254 | 4 | 0.011 s | 0.011–0.020 s | 0.13 MiB |
| 10 | 42,612 | 32,588 | 40 | 0.101 s | 0.100–0.101 s | 0.49 MiB |
| 40 | 170,833 | 131,648 | 160 | 0.415 s | 0.403–0.464 s | 1.35 MiB |
| 100 | 427,532 | 329,816 | 400 | 1.029 s | 1.015–1.109 s | 2.84 MiB |
| 300 | 1,292,733 | 999,816 | 1,200 | 3.125 s | 3.120–3.129 s | 6.79 MiB |

These are not upload latencies: embedding, original writes, SQLite and index
rebuilds are excluded. Python traced memory excludes native tokenizer/model
allocations and is not process RSS. The samples cannot establish p95, concurrency,
sustained growth, adversarial decompression safety or hard time/memory limits.
Do not mark I01 complete or enforce inferred resource limits from these numbers.
Owner subsequently approved and implementation enforces initial count limits of
300 PDF pages, 2,000,000 extracted characters and 5,000 chunks per document,
retaining the existing 10 MB input limit. They provide fixture headroom, not proof
of safe behavior on arbitrary PDFs. No hard timeout or memory isolation was approved
or implemented by this count-limit decision.

### Daily-use stabilization pass — 2026-12-20

Implemented generation-independent document-scoped search; reason-coded reranker
recovery without an invalid-input cooldown; page/range allocation and requested
neighbors; independent comparison sides; partial source-sampled summaries; bounded
explicit checklist searches; literal-safe citation cleanup and on-demand quote
inspection. A text-only PDF heading heuristic produced three false assignments on
generated counterexamples, so inferred PDF headings were **not** adopted.

New chat attachment spaces carry explicit ownership. Legacy/shared spaces are not
adopted by name. Chat deletion now removes searchable metadata and queues exact
original/cache cleanup in one transaction, with bounded restart/deletion retries.
The browser no longer tries to infer ownership and delete files itself. Failed
cleanup is counted without publishing paths.

Upload grants local indexing only. Sharing is an explicit separate control;
pre-policy grants require reconfirmation. Document-derived history carries source
provenance into later plain-chat answers. History text and provenance are read in
one SQLite snapshot, then checked before model construction and each dispatch.
Unattributable older exchanges remain locally readable but require a fresh cloud
conversation. Deleted sources and revoked grants cannot be redisclosed through
recorded history. This includes derived answers after the original exchange leaves
the configured history window.

Messages, source validation and citations commit atomically. Request-ID lookup can
reconcile a lost final stream event without invoking a model again. A still-unknown
completion is not restored as a ready-to-resend draft. This is not a general
idempotency guarantee for transport loss before the response headers arrive.

Document-grounded turns neither advertise tools nor authorize tool execution.
Explicit sample-tool/general routes and the frozen Phase 2 rollback retain their
previous behavior. Remote Markdown images are omitted; source quotes render as
literal text. Mixed escaped-literal text nodes conservatively retain cosmetic
markers rather than risk altering program syntax.

The UI resolves attachments before enabling send, supports failed-lookup retry,
and keeps drafts, pending streams, uploads and errors with their originating chat.
PDF coverage and individual batch failures remain visible without discarding
successful uploads. The isolated Chrome demo checked desktop/reopen, source page
17, 38/40-page extraction coverage, grant/revoke, comparisons, literal numeric
program syntax, 390 px overflow and settings keyboard focus restoration.

#### Generated full-pipeline performance (not release qualification)

`evals/experiments/phase3_load.py --cached-models` ran three uploads per size with
cached BGE and L6, full local extraction/chunking/embedding/file/SQLite/index work,
but no ASGI/browser or answer generation. Configuration/hardware and raw stage,
CPU and sampled RSS records are in ignored `.p3-work/phase3-dec20-load.json`.
Workload: 48 visible ASCII lines/page; 1/10/40/100/300 pages; one document per size
run in a new workspace; shared process/models; only the first embedding setup cold.
Also tested increasing same-workspace counts 1/10/20/100, simultaneous upload/query,
and 30 fixed-corpus reindex/query cycles. Windows 10 build 19045, Python 3.13.5,
AMD64 Family 23 Model 113, six logical CPUs; RSS sampled at 50 ms.

| Pages | Upload p50 | Descriptive p95 (three samples) |
|---|---:|---:|
| 1 | 0.250 s | 1.058 s |
| 10 | 3.392 s | 3.617 s |
| 40 | 13.801 s | 13.889 s |
| 100 | 34.818 s | 35.020 s |
| 300 | 104.789 s | 106.322 s |

At 40 pages, embedding dominated (~13.3 s), compared with extraction ~0.16 s,
chunking ~0.29 s and index rebuild ~0.004 s. The concurrent ten-page upload/query
completed in 3.283/0.152 s. Thirty sustained cycles ended at ~901.5 MiB sampled
process RSS, effectively unchanged from their start. These samples do not prove
absence of a leak, reliable p95, adversarial parsing safety or an approved SLO.
No speculative storage, batching, locking or background API change was adopted.

#### Development ranking comparison

Ignored `evals/reports/phase3-dec20-development.json` records six configurations,
four generated queries and three repeats, plus FTS5/BM25, query instruction and
cached L6/L12 checks. L6/L12 both ranked the explicitly matching fixture first;
L12 warm raw-score runs were ~55–57 ms versus L6 ~40–45 ms for three candidates.
Three answered topics and one unsupported query cannot establish model superiority
or calibrate support. Keep current provisional defaults. Candidate-depth sensitivity,
informal-question false refusals and broader independently reviewed development
evidence remain open.

#### Capture and compatibility

`python -m evals.adapters.compatibility` reports readiness without loading any
goldens or importing a judge. Legacy Phase 1, Phase 2 and capture `--help` commands
exited 0. No protected runner was executed. Capture itself no longer requires
DeepEval package metadata. Optional semantic scoring remains explicitly blocked.

Capture retains distinct candidate stages and delivered evidence. Separate
post-response depth-ten reads cannot change generation's original five; per-query
lists are retained for comparisons. Generation drift invalidates the extra read.
A generated ASGI rank-seven test confirms rank seven is measurable while generation
still sees five, with one saved exchange. Historical shallow captures remain
unavailable at depth ten.

Resume identity includes effective retrieval configuration/actual tokenizer,
generator selection/catalog/history policy, actual application/measurement source
bytes, parsed cases/labels/corpus and runtime environment. Mismatched or old
unqualified identities are rejected; recorded failures are retained and completed
captures remain immutable.

#### Remaining boundaries

This is **not** a completed or accepted v0.3 release. See `PHASE3_STATUS.md`.
POSIX parser verification, calibrated support decisions, summary-quality review,
independently reviewed scenario coverage, final qualification and
separately authorized protected/live evaluations remain pending. Back up a
consistent database/files pair before applying migrations to owner data; this
pass operated on disposable/generated state only. Retrieval configuration rollback
does not undo the additive ownership/provenance schema.

### Tokenizer and cache identity / recovery (D05)

On first structured indexing or workspace validation, bind the actual tokenizer
serialization identity in addition to package versions/settings. Loading remains
lazy; local inventory reports pending validation without loading the model. A
changed identity creates new chunk IDs through the versioned configuration and
uses the existing staged atomic replacement. Citation snapshots survive replacement.
Legacy `v1` remains unchanged.

FAISS cache loading now requires both payload and ordered-ID checksums; older
sidecars missing these fields rebuild from SQLite. Rebuild validates finite
vectors and unique string IDs. Changing effective index version clears memory
entries. SQLite vector compatibility also checks NaN/Inf, not only blob length.
This scans stored vectors during validation; sustained/concurrent performance is
still I01/I02 work. Checksums detect accidental corruption, not a local adversary
who can recompute them and rewrite authoritative files.

`backend/tests/test_p3_cache_identity.py` covers changed actual identity, preserved
citations, reordered/duplicate/invalid IDs, missing checksums/files, damaged vector
cache, version changes, nonfinite authoritative vectors, rebuilding a cache without
originals, blocking migration on missing originals and rollback mid-transaction.
Previous compatible state remains usable after restart. Final cumulative offline
result: 317 passed, 4 skipped, 2 existing warnings. Cached BGE/reranker/generated
conversation checks: 24 passed. No owner workspace was opened or migrated.

Latest 2026-12-20 pass: **448 offline tests passed, 4 skipped**, two existing
provider warnings; **25 cached-model checks passed**; **44 frontend tests passed**;
production build/typecheck passed; metric arithmetic **4 passed, 1 optional skip**.
The isolated Chrome flow passed backend restart, ownership-preserving deletion,
source inspection, revoked sharing, desktop and narrow-screen checks. The
remaining qualification boundaries above still apply.

### Isolated parser and document budgets (owner-approved continuation)

The corrected generated-only child profile `.p3-work/phase3-dec20-parser.json`
measures the real interpreter, not the Windows virtualenv redirector: 1/40/300
pages × three repeats, sampled every 5 ms, maximum 95,854,592 bytes RSS /
85,823,488 bytes private memory and 3.015 seconds process duration. These benign
fixtures justify provisional headroom, not adversarial completeness.

PDF uploads now use one ephemeral child with 30 s wall time, 512 MiB Windows
committed-memory / POSIX address-space limit and bounded input/output. Environment
credentials are not forwarded; isolation failure never falls back in-process.
Real Windows tests verify memory allocation failure, timeout termination, bounded
output, busy rejection and recovery. Extraction/page-error tests remain intact,
with API fault injection moved into the actual child. POSIX has not been executed.
This is resource containment, not a filesystem/network security sandbox.

Document-only turns enforce 32,000 characters for system/history/current input,
2,048 provider output tokens, 60 seconds waiting and one invocation. History is
packed in whole recent exchanges; oversized current evidence asks for narrowing.
Timeouts do not retry, persist a late answer or release the occupied call slot
before the original work finishes. Ordinary chat/sample tools and frozen legacy
comparisons retain their prior policy. Long-document summaries remain explicitly
partial; no complete-synthesis quality claim is made.

Focused budget/security/real-parser checks: **26 passed**. Cached local
BGE/L6/chunking/conversation checks: **25 passed**. No live provider or judge used.
Historical checkpoint: cumulative offline runner **469 passed, 4 skipped**, two existing provider
warnings. Frontend: **44 passed**; production build/typecheck passed.
Browser verification was not repeated for this backend-only continuation.

### Window support policy — shipped default

After an owner-authorized original-PDF development probe reproduced false
refusals and a source-reference-only result, the owner approved implementing and
testing a replacement policy (ADR 0011). On 2026-12-21 the owner approved
promoting it as the local default on the `hybrid_rerank` path and committing the
current changes; release quality gates remain open.
Increasing candidate depth 20→40 and replacing cached L6 with L12 did not fix the
tested failures. Blind cutoff lowering/query shortening admitted a tested
unsupported request, so neither was adopted.

`windows` is the default whenever `CHOTU_RETRIEVAL_STRATEGY=hybrid_rerank`; any
other strategy resolves to `cutoff`, and an explicit `CHOTU_SUPPORT_POLICY`
overrides either way. `windows` requires `hybrid_rerank`; Phase 2 capture
explicitly retains the cutoff/legacy path. The `windows` policy keeps original
whole-chunk rank scores, and
separately scores at most eight 45-word literal windows per candidate with at most
150 verbatim same-page prefix characters. Existing Markdown heading context is
used for Markdown. It never inserts those prefixes into citation quotes.
The existing numeric cutoff gates the window score; `support_checked` and
`support_window_logit` distinguish it from `reranked_before_cutoff` and the
original `reranker_logit`.

Only narrow standalone topic-presence wording is normalized for the window
check, with all topic tokens additionally required in the source/context.
Constrained factual questions, generation input and stored user questions remain
unchanged. Support-check failure is a distinct 503 `support_unavailable`, without
an unchecked hybrid fallback. Phase 2 capture explicitly retains `cutoff`.
Effective capture fingerprints include the policy; no index migration is needed.

A follow-up to a cited topic-presence question resolves from its topic (e.g.
`What about deletion?` searches `avl trees deletion`) rather than the raw
phrasing, so the composed query does not invert meaning.

The private original-PDF probe passed **62/62 development checks** under the
candidate policy, including the previously failing cases and added unrelated
questions, with direct API checks of the deletion and source-limitations requests.
This does not establish answer correctness or semantic entailment:
the demo answerer was used, windows can miss qualifiers, and maximum window
scores still need broader independent calibration. Original/raw private artifacts
remain excluded from Git and CI.

Trade-offs: roughly **2–4 s retrieval versus ~1 s** for the original policy on this
machine, with two sequential local scoring passes bounded by the existing
per-pass timeout. This is not a release performance pass; release quality gates
remain open. Cumulative verification after promotion: **488 passed, 4 skipped**,
two existing provider warnings; cached model/chunking/conversation checks
**25 passed**; frontend **44 passed**; typecheck and production build passed.
No live provider/judge calls or new dependencies. Browser verification was not
repeated for this backend-only change.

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
