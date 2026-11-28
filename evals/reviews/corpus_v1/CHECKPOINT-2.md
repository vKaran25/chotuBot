# CHECKPOINT 2 - Synthetic documents awaiting owner review

All seven requested retrieval documents have been created. Each authoring
source has `synthetic: true` front matter followed immediately by the exact
fictional banner as its first body content. The delivered PDF has the banner
on every page, `synthetic: true` visibly on the first page and in its footer,
and fictional/synthetic PDF metadata.

Nothing is human-approved yet. This checkpoint asks for approval of the
synthetic DOCUMENTS only, not approval of any questions. There are no draft
questions yet, and the corpus is not frozen.

## Documents

All paths below are relative to `A:\golds\evals\fixtures\synthetic\`.

| Document ID | File | Verified words | Approximate target | Structure / intended use |
|---|---|---:|---:|---|
| SYN-01 | `qa-policy-defect-codes.md` | 1,253 | 1,200 | Severity table, near-duplicate identifiers, prose-only DEF-0902 |
| SYN-02-V1.2 | `meridian-spec-v1.2.md` | 1,405 | 1,500 | Older profile with its own limits and routes |
| SYN-02-V2.0 | `meridian-spec-v2.0.md` | 1,456 | 1,500 | Changed limits, deprecated route, explicit supersession |
| SYN-03 | `atlas-api-reference.pdf` | 3,227 | 3,500 | Nine text-layer PDF pages, unusual routes, parameter tables, code examples |
| SYN-04 | `helios-architecture-guide.md` | 5,847 | 6,000 | Exactly five heading levels; seven distinct component-specific Failure modes paths |
| SYN-05 | `incident-report-014.txt` | 2,401 | 2,500 | Timeline, final cause, and repair owner in separate distant numbered sections |
| SYN-06 | `project-notes-lookalikes.md` | 1,499 | 1,500 | Six similarly named projects with distinct facts and deliberate gaps |

All counts are within 10% of the approximate targets. Markdown/TXT counts
include authoring markup. The PDF count uses text from the actual app
extractor and excludes Markdown delimiters removed during rendering.

## Supporting files, excluded from retrieval

- `_facts_ledger.md`: 596 indexed source blocks/page entries. Headings,
  prose, table rows, code examples, and the complete PDF page text are retained
  with file/section or physical-page locations. These are source-block entries,
  not a claim of 596 independent atomic facts.
- `atlas-api-reference.source.md`: the Markdown authoring source for the PDF.
  Future answer evidence must cite the delivered PDF, not this support file.
- Hashes, byte sizes, app-extraction results, and per-page PDF character counts:
  `A:\golds\evals\reviews\corpus_v1\synthetic_inventory.json`.

## Checks performed

- Opened Orion before naming the synthetic material. Orion's existing names
  include Orion, Kestrel Lab, Ladakh, and Rajasthan. None appears in the new
  synthetic document bodies.
- Called the actual app's `validate_and_extract` for every retrieval file.
  The Atlas PDF produced text on all nine physical pages.
- Rendered and visually inspected all nine Atlas PDF pages. Tables and
  code were readable without clipping or overlap. The parameter-boundary
  table continues onto the last page with its header repeated.
- Checked exact fictional labels, front matter, unique document IDs, word
  targets, repeated heading paths, prose-only code placement, and distant
  incident sections.
- Rebuilt the PDF and required identical bytes to check reproducibility.
- Nine local preparation checks passed, including exact source-to-PDF prose/code
  preservation, recorded hashes, fictional labels, and incident-section anchors.
- Git confirms all previously tracked files are unchanged. The local environment,
  caches, and PDF previews are ignored; new fixture attributes leave existing
  fixture line-ending rules unchanged.
- Did not run embeddings, retrieval, model calls, evaluations, or scores.

## Owner review

Skim every retrieval document for two things:

1. Does it read like a believable document rather than random facts?
2. Is it unmistakably fictional?

Read these three most carefully:

1. `meridian-spec-v2.0.md`: compare its Capacity contract and Supersession and
   migration sections with v1.2. The profile-specific rules must be clear,
   including the deprecated-route bridge exception.
2. `atlas-api-reference.pdf`: check the fictional label, legible tables and
   examples, and selectable text. Page 8's boundary table continues on page 9.
3. `project-notes-lookalikes.md`: check that similar names identify genuinely
   different projects, and that an intentionally missing budget/date is not
   accidentally supplied elsewhere in the same entry.

Also glance at the Helios component headings to confirm the repeated
Failure modes headings feel natural within the guide.

Reply `approved` to accept these synthetic documents, or list the filename
and requested changes. No commit/tag is requested at this checkpoint.
