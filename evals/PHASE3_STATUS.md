# Phase 3 status — 2026-12-20

**Implementation in progress; release acceptance NOT granted.**
See Git history for the implementation checkpoint revision. Specifications and
ADRs remain Git-ignored; generated reports/state stay in ignored paths. A separate
owner-authorized local PDF probe was run; its document and raw results are excluded
from publication. Protected datasets and live/judge calls were not accessed.

## Implemented and tested in this pass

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
| F03 quality | Approved input/output/time/call budgets are enforced; summaries remain explicitly partial source samples, not complete full-document synthesis. |
| I01–I03 | Full cold/restart/load qualification, approved budgets and storage comparison; current generated measurements are descriptive, not release gates. |
| J04–J07 | Independently reviewed scenario matrix, full missing-label/error/paired arithmetic and judge-gate mocks, final CI/security/rollback reconciliation, fixed methodology and owner-approved numeric gates. |
| K01–K06 | Final generated demonstration, authorized immutable candidate/fresh-checkout reproduction, separately authorized protected/local and cloud/judge evaluations, independent review and explicit owner acceptance. |

Original T17 chronology is still unverified. Original T21/T28/T31/T34 and protected
comparison tasks remain open to the extent their original conditions are unmet.
No acceptance criterion was weakened to make an implementation pass.

## Important operating limits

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
