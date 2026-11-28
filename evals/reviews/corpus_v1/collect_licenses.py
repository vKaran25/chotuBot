"""Fetch license files discovered in the exact pinned repository trees; save local notices."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

from prepare_public import ROOT, REVIEW, sha256, validate_content, write_json

OUT = ROOT / "evals/fixtures/licenses"
SOURCES = [
    ("PUB-02-LICENSE.txt", "https://raw.githubusercontent.com/google/styleguide/8bdadbb0732b387aaa26f553dd9033484d1a2071/LICENSE"),
    ("PUB-03-LICENSE.txt", "https://raw.githubusercontent.com/OAI/OpenAPI-Specification/42a9e3d4eddade52363a5c4fac852e80681c2fe5/LICENSE"),
    ("PUB-05-06-LICENSE.txt", "https://raw.githubusercontent.com/PagerDuty/incident-response-docs/464fc9d3e47e19e9d8da17cec1a41dc09624e95a/LICENSE"),
    ("PUB-07-LICENSE.md", "https://raw.githubusercontent.com/OWASP/ASVS/5cf9b032440be53ce345ab3c130fda46ba1ce7a2/LICENSE.md"),
    ("PUB-08-LICENSE.md", "https://raw.githubusercontent.com/OWASP/ASVS/d31389d213b320cc2ef0cb1c30792cc80104d8ff/LICENSE.md"),
    ("PUB-10-LICENSE.txt", "https://raw.githubusercontent.com/langchain-ai/docs/ba020fb8603ab6480628cad12ef7605a36f89f21/LICENSE"),
    ("CC-BY-SA-3.0-legalcode.html", "https://creativecommons.org/licenses/by-sa/3.0/legalcode.en"),
    ("CC-BY-SA-3.0-legalcode.txt", "https://creativecommons.org/licenses/by-sa/3.0/legalcode.txt"),
]


def validate_license(filename: str, data: bytes) -> None:
    if filename.endswith(".html"):
        text = data.decode("utf-8")
        if not text.strip() or "Attribution-ShareAlike 3.0" not in text:
            raise ValueError("Expected the official CC BY-SA 3.0 legal-code page, not an error page.")
    else:
        validate_content(filename, data)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    receipt_path = REVIEW / "license_inventory.json"
    old = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.exists() else []
    previous = {row["filename"]: row for row in old}
    rows = []
    for filename, url in SOURCES:
        path = OUT / filename
        try:
            row = previous.get(filename, {})
            if not path.exists():
                with urlopen(Request(url, headers={"User-Agent": "chotuBot-corpus-preparation/1.0"}), timeout=60) as response:
                    data = response.read()
                    validate_license(filename, data)
                    row = {"retrieved_at_utc": datetime.now(timezone.utc).isoformat(), "resolved_url": response.geturl()}
                with path.open("xb") as output:
                    output.write(data)
            data = path.read_bytes()
            validate_license(filename, data)
            if row.get("sha256") and row["sha256"] != sha256(data):
                raise ValueError("Existing license bytes changed since previous inventory.")
            rows.append({**row, "filename": filename, "path": path.relative_to(ROOT).as_posix(),
                         "source_url": url, "bytes": len(data), "sha256": sha256(data),
                         "counts_for_retrieval": False})
            write_json(receipt_path, rows)
            print(f"{filename} | {len(data)} bytes | {sha256(data)}", flush=True)
        except Exception as exc:
            print(f"STOP: license download\nURL: {url}\nFILE: {path}\nREASON: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1

    public = ROOT / "evals/fixtures/public"
    pep = (public / "pep-0008.txt").read_text(encoding="utf-8")
    rfc = (public / "rfc-9457.txt").read_text(encoding="utf-8")
    nist = json.loads((REVIEW / "nist_extracted_pages.json").read_text(encoding="utf-8"))
    notices = [
        ("PUB-01-public-domain-notice.txt", pep[pep.index("Copyright\n========="):], "PUB-01", "Copyright"),
        ("PUB-04-IETF-Trust-notice.txt", rfc[rfc.index("Copyright Notice"):rfc.index("Table of Contents")], "PUB-04", "Copyright Notice"),
        ("PUB-09-NIST-notice.txt", next(p["text"] for p in nist["pages"] if p["page"] == 3), "PUB-09", "physical PDF page 3"),
    ]
    for filename, text, doc_id, location in notices:
        data = text.encode("utf-8")
        path = OUT / filename
        if path.exists():
            assert path.read_bytes() == data, f"Existing notice changed: {path}"
        else:
            with path.open("xb") as output:
                output.write(data)
        rows.append({"filename": filename, "path": path.relative_to(ROOT).as_posix(),
                     "source_doc_id": doc_id, "source_location": location,
                     "bytes": len(data), "sha256": sha256(data), "counts_for_retrieval": False})
    write_json(receipt_path, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
