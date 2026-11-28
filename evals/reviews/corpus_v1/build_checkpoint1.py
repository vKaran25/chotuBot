"""Build the public-file verification report from locally checked source bytes."""
from __future__ import annotations

import json
from pathlib import Path
from prepare_public import ROOT, REVIEW, sha256

inventory = json.loads((REVIEW / "public_inventory.json").read_text(encoding="utf-8"))
rows = inventory["documents"]
assert len(rows) == 10 and all((ROOT / r["path"]).is_file() for r in rows)
assert all(sha256((ROOT / r["path"]).read_bytes()) == r["sha256"] for r in rows)
licenses = json.loads((REVIEW / "license_inventory.json").read_text(encoding="utf-8"))
assert all(sha256((ROOT / r["path"]).read_bytes()) == r["sha256"] for r in licenses)
pdf = next(r for r in rows if r["doc_id"] == "PUB-09")
assert pdf["pages"] == 36 and all(p["characters"] > 0 for p in pdf["characters_per_page"])
orion = ROOT / "evals/fixtures/phase2/orion-field-notes.md"
assert sha256(orion.read_bytes()) == "1805aa858953f25f1dd67c357bb1ff4243b5c5d1b5fd3b811e35ee6c1c4fa42b"
lines = [
    "# CHECKPOINT 1 - Public documents verified",
    "",
    "All ten specified documents downloaded successfully. Original bytes were preserved.",
    "No app code or existing fixture/dataset was changed; no evaluations or scores were run.",
    "",
    "| ID | Filename | Bytes | Words | Pages | Full SHA-256 |",
    "|---|---|---:|---:|---:|---|",
]
lines += [
    f'| {r["doc_id"]} | {r["filename"]} | {r["bytes"]:,} | {r["words"]:,} | {r.get("pages", "-")} | `{r["sha256"]}` |'
    for r in rows
]
lines += [
    "",
    "## Findings",
    "",
    "- Counts use Python whitespace splitting, including source markup; PDF words use the app-extracted text.",
    "- OpenAPI: 15,816 words versus approximate 15,814; ASVS 4.0.3: 4,817 versus 4,688; LangGraph: 3,810 versus 3,809. None exceeds the agreed 20% stop threshold.",
    "- ASVS 4.0.3's pinned license is CC BY-SA 3.0, not 4.0. Its notice and full official legal text are retained.",
    "- PEP 8 expressly dedicates the document to the public domain.",
    "- LangGraph's MDX snippet imports are absent from the standalone file. They were not fetched and cannot supply answers.",
    "- The NIST PDF has 36 physical pages with text on every page. Physical PDF page numbers, not printed page labels, will anchor evidence.",
    "- Detailed source, version, publisher, and license attribution is in `evals/fixtures/public/ATTRIBUTION.md`.",
    "- Verification used chotuBot's actual `app.rag.extract.validate_and_extract` with pypdf 7.2.0. Exact environment versions are in `toolchain.json`.",
    "",
    "## NIST extracted characters per physical PDF page",
    "",
    "| Page | Characters | Page | Characters | Page | Characters |",
    "|---:|---:|---:|---:|---:|---:|",
]
counts = pdf["characters_per_page"]
for i in range(12):
    cells = []
    for p in (counts[i], counts[i + 12], counts[i + 24]):
        cells.extend([str(p["page"]), f'{p["characters"]:,}'])
    lines.append("| " + " | ".join(cells) + " |")
lines += [
    "",
    "No scores were computed. These are file-integrity and extraction checks only.",
    "The corpus is NOT frozen yet; synthetic review and the owner's freeze commit/tag are still pending.",
]
(REVIEW / "CHECKPOINT-1.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print("\n".join(lines))
