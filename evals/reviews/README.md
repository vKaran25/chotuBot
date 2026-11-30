# Corpus provenance and preparation history

The active, owner-approved 100-question dataset is now
[`../datasets/golden_v2.jsonl`](../datasets/golden_v2.jsonl).
Read the questions in
[`../datasets/golden_v2.readable.md`](../datasets/golden_v2.readable.md).
The original `golden_v1.*` files remain the immutable 70-question baseline.
No decision sheet is required: the owner explicitly approved all 70 repaired
questions in chat, and that approval is recorded in the dataset metadata.

- [Finalization and cleanup](FINALIZATION.md)
- `corpus_v1/`: original frozen corpus provenance and the absence-search log
  still referenced by the approved questions. Manifest/attribution references
  to these files remain valid.
- `history/golden_v1-preparation.zip`: 34 superseded draft/review files, with
  their original repository-relative paths and bytes. This contains the old
  review's 64 PASS / 6 FIX verdicts and evidence of the six implemented repairs.
  Those are historical labels, not current unapproved questions.
- `_local/`: ignored working environment; not needed in the repository or CI.

The old archive's tools and checkpoints describe earlier stages. Do not
extract and run their builders against the approved baseline. The maintained
offline check is `python -B evals/validate_golden.py` from the repository root.

These records are not knowledge sources for RAG. Do not ingest this folder.
