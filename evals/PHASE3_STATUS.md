# Phase 3 status — 2026-12-27

**Implementation in progress; release acceptance NOT granted.**
See Git history for the implementation checkpoint revision. Specifications and
ADRs remain Git-ignored; generated reports/state stay in ignored paths. A separate
owner-authorized local PDF probe was run; its document and raw results are excluded
from publication. Protected datasets and live/judge calls were not accessed.

## Implemented and tested in this pass

### Exploratory audit repairs — 2026-12-27

- Owner requested focused repairs and shutdown of the isolated audit server;
  port 8879 now has no listener. Normal owner storage was not opened.
- Fixed redundant filename references in overview routing, removed resolved
  filenames from scoped factual search, aligned tool-disabled prompts with actual
  permissions, and reused identical same-source/context delivery slots.
- Budgeted Nemotron 3.5 Lightning turns disable thinking without changing token,
  time or call budgets. Provider length-finished output yields an explicit error
  before saving an answer/citations; known usage remains recorded, no retry.
- New synthetic regressions first reproduced 12 failures with three safe/control
  cases passing. Final full offline suite: **582 passed, 4 skipped**, two existing
  provider warnings; all **19 new repair checks** included. The earlier focused
  run passed 170 checks; cached tokenizer/reranker/conversation suite: **25 passed**.
- On two unrelated generated passages, cached L6 whole-passage scores changed
  from 4.100 to 5.076 and 1.959 to 4.155 after filename cleanup. Both were already
  above zero: this is not evidence of recovering all live false refusals.
- Frontend unchanged in this repair pass: 47 tests and explicit typecheck passed.
  No browser or live-provider remeasurement. Original audit findings are not
  relabeled as passes; support calibration and multipart/near-duplicate coverage
  remain open. No new dependencies, migration, paid calls, commit or push.
- See ADR 0015 for research sources, boundaries and rollback.

### Everyday document conversation continuation — 2026-12-25

- Complete bounded indexed text for one resolved short-file overview/review;
  preserve top-five factual retrieval, labelled large/aggregate summaries and
  unsupported-fact refusals. Missing, duplicate and ambiguous filenames clarify.
- Natural contiguous page ranges, attachment-overview/follow-up ordering, two-file
  comparison references and constructive résumé feedback. Authorized answer
  transformations reuse history without new source claims/citations.
- Four-entry workspace-index LRU, per-chat citation/draft cleanup, originating-chat
  upload failures and preservation of a typed prompt when its first attachment
  creates a session. No dependency, schema or provider change.
- Original legacy+dense selection, permissions and generation instructions retained.
- Final offline suite: **563 passed, 4 skipped**, two existing provider warnings.
  Cached local-model suite: **25 passed**. Frontend: **47 passed**;
  explicit typecheck and production build passed. `git diff --check` passed
  (only Git's existing LF/CRLF notices).
- Browser: isolated demo/hash/structured/hybrid with fresh synthetic storage.
  Reported typo request, missing-name clarification, source quote, reload/reopen,
  390 px no-overflow and owned-chat deletion passed; no console errors and zero
  pending cleanup. Final draft-transfer-only change was component-tested, not
  separately browser-replayed. Test server stopped; owner server not started.
- Specs/tasks/ADR 0014 and README updated locally. Specs/ADRs remain Git-ignored.
  Existing user changes and private untracked files preserved; no commit or push.

Known limits: routing is deterministic English, not general intent understanding.
Ambiguous references may clarify. Multi-file aggregates and over-budget summaries
remain sampled. Transformations retain historical provenance rather than issuing
newly verified citations. No live provider/judge calls, private document/database
access or golden evaluation. Sustained RAM, POSIX, semantic quality, exhaustive
independent scenarios and release acceptance remain pending.

- E01/E04: scoped local search, typed candidates, finite query vectors and distinct
  reranker error/recovery paths.
- D04/F01/F02/F04/F05: conservative PDF context decision, explicit page/neighbors,
  separate comparison sides, bounded reference checklist, literal-safe citations.
- G01–G04: explicit ownership, consent/provenance safeguards, atomic exchange/citation
  commit, read-only completion reconciliation and durable backend cleanup.
- H01–H04: attachment readiness/retry, per-chat pending state/drafts, explicit sharing,
  extraction coverage, batch errors and source inspection.
- J01–J03: compatibility status, generated capture, stage/depth alignment and
  effective resume identity. These do not count as benchmark quality acceptance.
- D02 resource implementation: bounded short-lived PDF child; real Windows
  memory/time/output enforcement and recovery tests pass. POSIX remains unverified.
- F03 budgets: 32,000 input characters, 2,048 output tokens, 60 s waiting and one
  call for document turns; whole history exchanges, no auto-retry or late saving.
- E03: `CHOTU_SUPPORT_POLICY=windows` separates whole-chunk ranking from bounded
  source-window relevance checks. The owner-authorized PDF probe passes 62/62
  development checks in that mode, including the previously failing cases and
  extra unrelated questions. Owner approved promoting it to the local default on
  the `hybrid_rerank` path on 2026-12-21; unset policy resolves to `windows`
  there and `cutoff` on every other strategy. Explicit `CHOTU_SUPPORT_POLICY=cutoff`
  remains the rollback. Follow-ups to cited presence questions now compose from
  the topic (e.g. `avl trees deletion`) rather than the raw phrasing.

Evidence and measurement limits: [PHASE3.md](PHASE3.md).

## Still open — do not silently mark complete

| Area | Remaining work / decision |
|---|---|
| D02 / G05 | Windows parser time/memory/output isolation is implemented and tested; verify POSIX and independently qualify adversarial/security cases. Resource containment is not an OS sandbox. |
| E02 / E03 / E05 | Broader independent calibration, rank-only/support harm analysis and approved numeric release gates. Candidate depth 20→40 and L6→L12 alone did not fix the local failures. The `windows` policy is now the local default and passes the local PDF/probe cases, but it is slower and uncalibrated for release: release quality claims remain open. |
| F03 quality | Approved input/output/time/call budgets are enforced. Eligible single short-file reviews use complete indexed text; large/aggregate summaries remain labelled samples. Live semantic quality and extraction completeness are not established by wiring tests. |
| I01–I03 | Full cold/restart/load qualification, approved budgets and storage comparison; current generated measurements are descriptive, not release gates. |
| J04–J07 | Independently reviewed scenario matrix, full missing-label/error/paired arithmetic and judge-gate mocks, final CI/security/rollback reconciliation, fixed methodology and owner-approved numeric gates. |
| K01–K06 | Final generated demonstration, authorized immutable candidate/fresh-checkout reproduction, separately authorized protected/local and cloud/judge evaluations, independent review and explicit owner acceptance. |

Original T17 chronology is still unverified. Original T21/T28/T31/T34 and protected
comparison tasks remain open to the extent their original conditions are unmet.
No acceptance criterion was weakened to make an implementation pass.

## Important operating limits

- Owner-approved 2026-12-23 (ADR 0013): informal whole-file overviews use bounded
  source context. Ambiguous no-match questions use one bounded answer call with
  authorized recent same-chat history and a no-document-evidence instruction.
  Explicit unsupported file questions still refuse locally; clear chat recall
  bypasses attachment retrieval. No cross-chat memory, extra classification call
  or unsupported citations. This changes runtime behavior, not release acceptance.
  Verification: **508 offline tests passed, 4 skipped** (two existing provider
  warnings); **25 cached-model checks**, **44 frontend tests**, typecheck/build
  passed. New behavior tested with scripted models in JSON/SSE; no live answer
  quality claim or golden evaluation. Browser flow was not rechecked.

- Owner-approved 2026-12-23 (ADR 0012): document sharing now defaults on for new
  workspaces and existing ones with no recorded choice. Explicit revocations and
  legacy grants reset for reconfirmation remain off. Controls moved from the chat
  banner to Settings. This supersedes earlier default-off summaries; dispatch,
  provenance and revocation checks remain enforced. Latest offline checks:
  **491 passed, 4 skipped**; frontend **44 passed**, typecheck/build passed.

- Approved input caps: 10 MB, 300 PDF pages, 2,000,000 extracted characters and
  5,000 chunks/document.
- Provisional parser limits: one child, 30 s wall time, 512 MiB committed memory
  on Windows / address space on POSIX, capped output. No in-process fallback.
- Document timeout stops waiting, not an already authorized remote inference.
  One outstanding call stays bounded and blocks new document calls until finished.
- Only explicitly owned chat sources are removed with a conversation.
  Legacy/shared workspaces remain safe and may require deliberate owner cleanup.
- Cleanup failure first revokes searchable access, then queues filesystem retry.
- Old grants require reconfirmation. Unattributable older history remains locally
  visible but cannot be sent to a cloud model through this pipeline.
- Unknown completion after a cut-off stream does not trigger an automatic resend.
  Transport failure before response headers is not fully idempotent.
- Exact model artifacts and the final revision must still be frozen for release.
- Preserve a paired database/original-files backup before an owner-data upgrade.
  Switching to legacy retrieval does not undo schema migrations.

Final browser rehearsal also restarted the isolated backend: source inspection,
ownership and revoked sharing persisted, and UI-only chat deletion cleaned the
owned comparison files while preserving the other conversation.

## Latest verification

- Cumulative offline runner: **488 passed, 4 skipped**, two existing provider warnings.
- Cached BGE/L6/chunker/conversation checks: **25 passed**.
- Frontend: **44 passed**; typecheck and production build passed.
- Metric arithmetic: **4 passed, 1 skipped** (optional isolated DeepEval adapter).
- Browser: isolated generated-only desktop/narrow/restart flow passed.
- Resource/budget continuation: real Windows child limits and JSON/SSE late-answer
  rejection tested; browser flow was not rerun for this backend-only continuation.
- No deployment, protected evaluation or live provider/judge call.
- Separate owner-authorized PDF development probe: 43/47 checks passed, with
  unresolved retrieval failures. These exploratory checks are not release gates;
  no defaults were changed or quality acceptance inferred.
- Subsequent policy probe: **62/62 development checks passed**, including
  direct API checks for the failing topics and added unsupported questions.
  Retrieval increased from ~1 s to roughly 2–4 s.
  Actual answer quality remains unmeasured: the probe uses the demo answerer.
- Default-window promotion (owner-approved 2026-12-21): shipped default is now
  `windows` on `hybrid_rerank`; tests that pin cutoff-specific fallback set
  `cutoff` explicitly. Committed locally; not pushed.

Owner-requested cleanup subsequently removed disposable local test databases,
probe scripts, raw development reports and browser screenshots. The results above
are historical summaries, not retained raw artifacts. Regression/evaluation source,
accepted baseline reports, model caches and original owner files were preserved;
new verification must regenerate its disposable state.

## Open owner decisions

1. Fixed release methodology, retrieval defaults and numeric gates before protected
    measurement. This is separate from authorizing private data or paid calls.

Parser isolation/profile/enforcement and provisional document budgets were approved
on 2026-12-20 (ADR 0010). They are no longer unanswered owner decisions.
