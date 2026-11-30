# ADR 0001 — Grade saved real-pipeline traces

Status: accepted implementation direction; judge/calibration and final baseline pending.

## Decision

Reuse `run_rag.py` dataset/source validation and answer/citation collection.
Capture through the real application factory and API using an isolated local
database. Evaluation-only wrappers record retrieval, delivered context and
usage without changing production interfaces or retrieval behavior.

Use DeepEval metrics against saved traces, a schema-aware explicit NIM judge,
and deterministic arithmetic only over human-reviewed relevance/evidence.
Pin the approved dataset and corpus hashes. Keep source permissions and human
approval separate from checksum verification.

## Alternatives

- Regenerate answers inside every metric run: fewer artifact boundaries, but
  repeated generation cost and mixed generator/judge variation.
- Add public debug/trace API fields: convenient external runner, but exposes
  excerpts and expands production/security scope unnecessarily.

## Consequences

Saved answers can be rescored without regenerating. Errors retain retrieval
information. The local in-process timings include ASGI harness overhead and
are not network/deployment benchmarks. Private PDFs, raw reports and credentials
remain local. Full scoring requires compatibility and independent human
calibration; unavailable labels remain unavailable scores, not fabricated zeros.

Evaluation assets stay in `evals/`; GitHub requires its thin trigger file under
`.github/workflows/`. Existing backend regressions stay in their existing location.
