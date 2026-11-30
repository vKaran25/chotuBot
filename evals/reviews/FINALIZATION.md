# Golden v1 finalized — 70 owner-approved questions

## Approval and final artifacts

The repository owner explicitly approved all 70 repaired questions in chat
and requested finalization without a separate decision sheet.

- Dataset: `evals/datasets/golden_v1.jsonl`
- Metadata and approval: `evals/datasets/golden_v1.meta.json`
- Readable copy: `evals/datasets/golden_v1.readable.md`
- Version: **1.0.0**
- Status: **70 approved, 0 candidates**
- Counts: 62 answerable, 8 unanswerable; 21 easy, 35 medium, 14 hard.
- Evidence: 136 positive answer quotes, 10 related abstention-context quotes,
  157 atomic claims. Quotes were checked against actual source locations.
- Source classes: 26 public-source questions, 41 new synthetic questions,
  3 existing fictional Orion questions. New synthetic sources account for
  58.6%; including fictional Orion gives 62.9%.

No question text, answer, atomic claim, evidence, ID or absence check changed
during promotion: only `status` changed from `draft` to `approved`.
The six previously repaired items are part of this approved baseline.

The owner reported “evaluated and approved”. That statement is recorded in
metadata, but no application-evaluation result artifact was supplied.
Only offline source/artifact validation and unit tests were run here.
No application performance claim or retrieval score is inferred.

### Verification completed

- Final validator: passed after cleanup (70 approved rows, 136 answer quotes,
  all pinned files and source locations).
- New offline unit suite: **13 tests passed**, including malformed references,
  excluded sources, draft rejection, duplicate checks and checksum failures.
- Generic dataset-skill approval checker, using a temporary schema adapter:
  70 approved records, zero errors or warnings.
- A throwaway Git index checkout with `core.autocrlf=true` preserved identical
  bytes for all **42** current/pinned artifact files. No commit or main-index
  changes were needed.

## Conservative cleanup

Archived **34** superseded files into
`evals/reviews/history/golden_v1-preparation.zip`, then removed their working
copies after verifying every archived member's bytes and ZIP CRC:

- The repaired draft JSONL and its draft metadata.
- Historical question verdicts, claim audit, integrity CSV, search/extraction
  dumps, independent-check outputs and six-repair diff/verification.
- One-off independent-review/report/render/repair/finalization scripts.
- Draft-only question specifications, builder, tests, coverage, checkpoint,
  readable copy, blank decision sheet and obsolete review instructions.

The archive's member list is the exact removed-file inventory; the metadata
pins the archive hash. Historical findings are preserved, not silently erased.
The archived blank decision sheet is not needed for the final set.

Removed only these reviewer-created disposable directories:

- `evals/reviews/_local/independent-qa-checkout/`
- `evals/reviews/_local/independent-pdf-previews/`

Preserved:

- All frozen fixtures and their exact bytes, including licenses, authoring
  support and negative format fixtures; the manifest/tag were not changed.
- Original tracked corpus-provenance files and preparation tooling, including
  files with pre-existing local modifications. These are historical, not
  dependencies of the new final-dataset validator.
- `evals/reviews/corpus_v1/absence_searches.json`, because approved no-answer
  items still reference it.
- The local Python virtual environment and unrelated temporary files.
- Earlier datasets, evaluator code and the pre-existing chat-answering move.
  This task neither reverted nor newly approved that separate relocation.

## Future checks and limits

`evals/validate_golden.py` and `evals/tests/test_golden_dataset.py` validate the
final artifact without importing the archived builders or requiring `.git`
history. Git attributes disable line-ending conversion for `golden_v1.*`,
the pinned absence-search log and the history ZIP, preserving their hashes
on Windows and Linux.

No GitHub Actions workflow, deployment integration, commit, push or new Git
tag was created. Those are separate tasks.

Retain v1 unchanged when adding the later 30 questions. Create a new dataset
and corpus version with the new materials rather than rewriting this approved
baseline. Source ambiguity, public-source memorization, synthetic bias and
licensing limitations remain documented in the final metadata.
