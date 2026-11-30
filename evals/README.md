# RAG evaluation — start here

## Current scope: retrieval only, no judge

The judge workflow below is historical and is not being run. Evaluate the saved
100-question retrieval traces without calling a model or changing retrieval:

```powershell
python -B -m evals.retrieval_eval --trace evals/reports/p2-live-instrumented-20261130.json --out evals/reports/p2-retrieval-only.json --public-out evals/results/phase2-retrieval-public.json
```

This reports **reference-match Precision@5** (chunks containing a complete
reference quote divided by five) and **reference-quote Recall@5** (distinct
reference quotes found divided by those expected, averaged per question).
Source identity, PDF page or text line range must match. Unicode ligatures and
whitespace are normalized; there is no fuzzy matching or LLM judging.

These are strict evidence-match diagnostics, **not exhaustive semantic relevance
scores or atomic-claim recall**. Relevant alternative wording and quotes split
across chunks may not match. Existing approved quote results are separated from
the new PDF excerpts in `annotations/retrieval-evidence-v2.json`, which are
source-verified drafts, not human-approved additions to the golden dataset.
The original questions/answers are unchanged. No-answer recall is N/A.
All 100 traces are processed, including the 26 generation errors; answer generation
does not affect these retrieval measurements. Full reports and the trace stay
local because they quote the private PDFs. `--public-out` writes the same counts
with the verbatim quotes removed; `evals/PROOF.md` explains the numbers and how
to verify them. Retrieval timing and index size are reused from the captured run.

## DeepEval Phase 2 → Phase 3 workflow

The approved dataset already lives here. Do not create another dataset.
`contract.json` pins the existing 100 questions, source metadata and both new
PDF hashes without changing v1 or the approved v2 answers.

Install into a **project-local virtual environment**, not the system Python:

```powershell
python -m pip install -e ".[dev]" -r evals/requirements.txt
python -B -m evals.ci
```

The existing local interpreter is `evals/reviews/_local/.venv/Scripts/python.exe`.
CI runs the existing backend regressions plus evaluation tests with external
sockets blocked (loopback remains available for Windows asyncio). The thin `.github/workflows/evals.yml` runs on pushes and PRs; no
credentials, private PDFs or live semantic scoring are needed there.

### Local sources and credentials

Keep the supplied originals (never regenerate them) and copy them to:

- `evals/fixtures/private/agents-guide.pdf` — 30 pages
- `evals/fixtures/private/ostep-process-scheduling.pdf` — 38 pages

They stay ignored until redistribution permission is established. The other
18 sources remain in their existing fixture locations. The original manifest
and `corpus-v1-frozen` tag are unchanged.

Put `NVIDIA_API_KEY=...` in the **project-root `.env`**, never in Git, CLI
arguments, reports or chat. Stop other applications using the same key during
live evaluation. Throttling controls this evaluator, not your account.

### 1. Capture the unchanged Phase 2 pipeline

```powershell
python -B -m evals.capture --phase p2 --live --out evals/reports/p2-traces.json
```

No separate server is required. The runner starts an in-process instance of
the real application, calls the actual API routes and uses an isolated database
under `evals/reports/p2-traces.state/`. It leaves your normal server, database
and workspaces alone. `--live` explicitly authorizes NIM generation and cloud
sharing of this evaluation corpus. Without it, the deterministic demo/hash
embedding smoke run is **not** a semantic baseline.

Every question starts a fresh session. The evaluation-only recorder wraps the
existing retrieval/context/usage boundaries; production code and public API
schemas are unchanged. It captures raw ranked hits before filtering, delivered
hits, fallback, model input, retrieval timing, usage/error records and resources
even when generation fails. Raw dense scores are cosine diagnostics; fallback
scores of `0.0` are synthetic, not cosine matches.

Each provider HTTP call is spaced by at least two seconds (at most 30 RPM),
including tool rounds and retries. Explicit 429/503 responses wait at least
60 seconds, honor longer `Retry-After`, and allow at most four attempts.
Read inactivity timeout is 600 seconds. Ambiguous transport failures and
malformed outputs are never silently resent. Each question's outcome is saved.

To continue only unrun cases, use the same selection and phase:

```powershell
python -B -m evals.capture --phase p2 --live --resume --out evals/reports/p2-traces.json
```

This checks source bytes, contract, application and workspace hashes. It skips
saved failures too; deliberate retry runs belong in separate reports.

### 2. Review evidence and retrieval annotations

```powershell
python -B -m evals.prepare_review --trace evals/reports/p2-traces.json --out evals/reports/evidence-review.json
```

This creates **candidates**, not fictional human approvals. The sheet includes
approved quotes, new PDF page text, required atomic claims and retrieved chunks.
A reviewer completes:

- `required_evidence_groups`: a mapping from stable group names to
  `{"claim_indices": [0], "alternatives": [{"doc_id": "...", "section_key": "...", "quote": "..."}]}`.
  Group alternatives supporting the same required evidence together.
- Each chunk's `relevant` boolean and covered `evidence_groups`.
- For no-answer cases, `absence_review`: review all 20 document IDs and record
  the search method/findings, not just a keyword match count.
- RAG-089's `rubric_decision`: explicitly resolve the footnote concern. A
  changed approved answer/rubric requires a new contract version, not an override.
- `status: "approved"` and a real `reviewed_by` only after actual review.

Exact quotes/sections and coverage of every required claim are validated.
An approved quote does not exhaust all possible relevant passages.
**Unjudged chunks stay unknown.** Precision@5 uses five as the denominator;
Recall@5 covers deduplicated required evidence groups. No-answer recall is N/A.
If Phase 3 retrieves new chunks, expand the same annotation file with reviewed
labels and **rescore both phases against its identical hash**.

### 3. Test Nemotron Ultra and calibrate

```powershell
python -B -m evals.deepeval_eval compatibility --live --out evals/reports/nim-compatibility.json
python -B -m evals.deepeval_eval score --live --calibration-batch `
  --trace evals/reports/p2-traces.json --compatibility evals/reports/nim-compatibility.json `
  --ids RAG-001,RAG-020,RAG-042,RAG-059,RAG-063,RAG-071,RAG-077,RAG-089,RAG-095,RAG-100 `
  --out evals/reports/calibration.json
```

These IDs are a proposed varied batch, not invented expected results. If a
selected answer failed operationally, choose another received answer covering
that behavior. Include both answerable and unanswerable cases.

The exact judge is `nvidia/nemotron-3-ultra-550b-a55b`. Compatibility probes test
schema-aware synchronous/asynchronous generation using JSON-object responses
plus Pydantic validation. The calibration batch additionally executes the real
DeepEval metric schemas. G-Eval uses the documented raw-score fallback; this
adapter does not claim log-probability support.

Read the generated **blind `calibration.human-review.md` sheet first**, grade
correctness and grounding independently, then compare with judge scores in the
JSON. Complete `calibration.human-review.json`, documenting disagreements and
your suitability decision. Approval is not an arbitrary agreement threshold.
Do not label assistant-written grades as human review.

Full semantic scoring rejects missing, stale or incomplete human calibration.
There is no automatic paid-provider fallback. DeepEval telemetry is disabled;
the harness does not call dashboard login, upload or `evaluate()`.

### 4. Score and freeze the Phase 2 baseline

```powershell
python -B -m evals.deepeval_eval score --live `
  --trace evals/reports/p2-traces.json --compatibility evals/reports/nim-compatibility.json `
  --calibration evals/reports/calibration.human-review.json `
  --annotations evals/reports/evidence-review.json --out evals/reports/p2-scores.json
```

Metrics: reviewed Precision@5/Recall@5; DeepEval Contextual Precision/Recall,
G-Eval correctness and Faithfulness; custom DeepEval citation accuracy and
correct refusal. Per-claim coverage verdicts are retained for ranked and
delivered context rather than adding another aggregate headline metric.
Citation coverage accompanies accuracy so an uncited factual answer cannot
look perfectly cited. Answerable false refusals are reported separately from
correct refusal on unanswerable cases. Positive faithfulness excludes no-answer
cases. Each metric reports its own scored/missing denominator; application
errors are retained rather than turned into semantic answers.

DeepEval's internal default pass flags are **not business gates**: only
continuous scores/reasons are exported. No quality threshold is invented.
`--resume` skips every recorded scoring attempt, including judge errors.

Reports remain `final_baseline: false` until calibration, reviewed evidence,
whole-corpus absence and retrieval labels are complete for all 100 questions
and no judge errors remain. Operational application failures can still be part
of a fully measured baseline; they are never replaced with retry successes.

Performance uses nearest-rank p50/p95, includes failed requests, and separates
retrieval from response timing. Response timing excludes citation-detail GETs,
inter-question waits and judge work, but includes in-request provider backoff.
Memory is sampled process RSS every 50 ms (a sampled peak, not an exact peak);
CPU is process CPU time. Index/cache and SQLite/vector bytes are separate.
Both generator and judge record known tokens and missing usage; incomplete
usage is not zero. NIM access is owner-reported free; monetary estimates stay
unknown without a supplied tariff. Hardware/load must be comparable for timing.

**Only then implement Phase 3.** Preserve the generator, prompts, corpus,
questions, references, judge, rubric and scoring configuration.

### 5. Compare Phase 3

Capture with `--phase p3` into a new report and score with the same configuration.

```powershell
python -B -m evals.deepeval_eval compare --before evals/reports/p2-scores.json `
  --after evals/reports/p3-scores.json --out evals/reports/p2-vs-p3.json
```

Comparison rejects changed contracts/generators/scoring definitions and
different question selections. It reports individual improvements,
regressions, unchanged values, unavailable scores and operational statuses.
Performance deltas are separate; small judge-score differences are not
automatically meaningful improvements.

All raw traces, calibration/review sheets and scores are private/ignored.
Earlier first-run, retry and provisional assistant grades remain historical;
none becomes a DeepEval baseline merely by installing this framework.

## Your 100 questions

- **[Read all questions, answers and source locations](datasets/golden_v2.readable.md)**
- **[Machine-readable dataset](datasets/golden_v2.jsonl)**
- [Approval, hashes, source inventory and limitations](datasets/golden_v2.meta.json)

100 owner-approved questions: **88 answerable, 12 unanswerable**.
The owner reported the new 30 verified in chat. The original 70 are unchanged.
The obsolete 30-question candidate file has been replaced by v2.

The original metadata records the historical chat-only verification limits.
Both original PDFs are now available locally and their bytes are pinned by
`contract.json`; stable URLs and redistribution permissions remain unverified.
Public availability is not a redistribution license.
Four new no-answer questions are scoped to the supplied materials, not a
verified search of the entire expanded corpus. These limits remain in metadata.

## Check offline

From the repository root, using your project's Python environment:

```powershell
python -B evals/run_rag.py check
python -B evals/validate_golden.py
python -B -m unittest discover -s evals/tests -v
```

The first command checks v2 structure, hashes and original source files.
The second retains v1's stricter exact-quote validation. Neither calls a model.
The existing local interpreter is `evals/reviews/_local/.venv/Scripts/python.exe`
if `python` does not refer to your configured environment.

## Run against your chatbot

Start the app normally. Use the **exact 30-page agents PDF** and **38-page
combined OSTEP extract** supplied in chat, not a newer guide or the full book.
Put both files in **`3_ques_dataset/`** at the repository root. Original
filenames are fine: the runner identifies the 30- and 38-page PDFs automatically.
This folder's files are ignored by Git except its README. The original PDFs
have not been recreated from the pasted text.

```powershell
python -B evals/run_rag.py run `
  --out evals/reports/rag-smoke.json `
  --ids RAG-071,RAG-095
```

That command requires the app's **demo provider** and only tests wiring.
For a real-model run, configure the app for NVIDIA NIM and add `--live`:

```powershell
python -B evals/run_rag.py run --live `
  --out evals/reports/rag-live.json
```

**`--live` authorizes cloud model calls and document-sharing consent for the
new evaluation workspace; it can incur provider costs.** Without `--ids`, all
100 questions run. The default local app URL is `http://127.0.0.1:8765`;
override with `--base-url`. No remote URLs are accepted.
If your PDFs are elsewhere, pass `--agents-pdf 'path\guide.pdf'` and
`--ostep-pdf 'path\extract.pdf'` explicitly.

The runner:

1. Validates the original source hashes and extracts both new PDFs to check
   readability and page counts. New source hashes are recorded in the report,
   but cannot be compared with unavailable original chat-attachment hashes.
2. Creates a separate workspace and uploads only the 20 intended source
   documents. It does not ingest question files, licenses, negative fixtures or
   review history, or change your existing workspaces.
3. Sends only each question, in document mode with a fresh session.
4. Saves answers, cited excerpts/locations, model, source hashes and timing
   after each question. Transport timeouts/connection failures are not retried
   automatically: the server may already have processed the question.

The new workspace/sessions remain in the app for inspection. No automatic
deletion is performed. Interrupted runs retain partial results. To continue the
remaining unrun questions without uploading again:

```powershell
python -B evals/run_rag.py resume --live --report evals/reports/rag-live.json
```

Resume verifies the dataset, source files, provider/model and workspace inventory.
It skips every recorded attempt, including failed attempts; errors are not
silently replaced with successful retries. Known `502 malformed_model_output`
responses are recorded and the remaining questions continue. Other operational
failures stop the run. Use a new report path for a deliberately fresh run.
Reports may contain source excerpts; keep them private.

### Your key's 40 requests/minute limit

- Runs are sequential, with **eight seconds after each completed question**
  before the next starts (at most about 7.5 chat submissions/minute).
- Slow responses get a **600-second read-inactivity timeout**. Increase it with
  `--timeout 1200` if needed; connection establishment still has a 10-second limit.
- Explicit HTTP 429 responses wait at least **60 seconds**, honoring a longer
  `Retry-After` header. The app wraps provider failures as
  `503 provider_unavailable`, so those also receive bounded retries.
- Default: three retries, backing off 60/120/240 seconds, or longer when the
  header requests it. Use `--retries 0` to disable these retries.
- Other requests using the same API key and internal provider/agent retries
  also count toward the key's quota. The evaluator is not an account-wide limiter.
- If the transport times out even after the long wait, the partial report is
  saved and the run stops; it does not blindly submit the same question again.

## Grade and summarize

```powershell
python -B evals/run_rag.py review --report evals/reports/rag-live.json --reviewer 'Your name'
python -B evals/run_rag.py summary --report evals/reports/rag-live.json
```

Review displays the expected answer, required claims, reference locations,
actual answer and cited excerpts. Grade **answer correctness** and **grounding**
separately as `pass`, `fail` or `pending`; accurate paraphrases are allowed.
For no-answer questions, require abstention on the missing fact, allowing
accurate related context. Do not pass invented details.

This is **human grading**, not an automatic semantic/LLM judge. The runner does
not pretend exact wording, citation presence or a successful HTTP call proves
correctness. Citation-source overlap is diagnostic only, not retrieval recall.
Final pass rates require a completed live run and all grades. Demo results
never represent real-model accuracy.

Exit codes: `0` = check passed / all selected reviewed cases passed,
`1` = completed grading has failures, `2` = pending grades, unrun cases or
operational errors, `130` = interrupted.

## What belongs in Git?

Keep:

| Path | Why it stays |
|---|---|
| `datasets/golden_v2.*` | Active 100-question dataset |
| `datasets/golden_v1.*` | Immutable approved baseline and its hash dependencies |
| `run_rag.py`, `validate_golden.py`, `tests/` | Evaluation runner and offline checks |
| `fixtures/` | Source documents, licenses and existing app/test fixtures |
| `reviews/` except `_local/` | Source provenance and pinned historical records |
| `chat-answering/`, `evaluators/`, `datasets/phase1-golden.v1.json` | Existing evaluations used by other tests |

Do **not** push virtual environments, caches, API keys, private PDFs or generated
reports. `reviews/_local/` and `evals/reports/` are already ignored.
Do not delete support folders just to show fewer files: app/tests and approved
hash references still depend on them. Preparation history is already archived
in `reviews/history/golden_v1-preparation.zip`.

The legacy capture runner below is retained for earlier reports. The new
DeepEval workflow above is the route to a Phase 2/3 baseline; live execution
and human approval remain explicit. The frozen v1 manifest/tag is unchanged.
