"""Download only the owner's public-source URLs, or verify existing local copies.

Run with the isolated environment's Python and -B. No app startup or evaluations.
Default mode is local-only. --download permits fetching missing files, never replacing them.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[3]
PUBLIC = ROOT / "evals/fixtures/public"
REVIEW = Path(__file__).resolve().parent
INVENTORY = REVIEW / "public_inventory.json"
SOURCES = [
    ("PUB-01", "pep-0008.txt", "https://raw.githubusercontent.com/python/peps/c245830396106da832e7761e2a57cfec2265946e/peps/pep-0008.rst", 7153),
    ("PUB-02", "google-python-style-guide.md", "https://raw.githubusercontent.com/google/styleguide/8bdadbb0732b387aaa26f553dd9033484d1a2071/pyguide.md", 15138),
    ("PUB-03", "openapi-3.1.0.md", "https://raw.githubusercontent.com/OAI/OpenAPI-Specification/42a9e3d4eddade52363a5c4fac852e80681c2fe5/versions/3.1.0.md", 15814),
    ("PUB-04", "rfc-9457.txt", "https://www.rfc-editor.org/rfc/rfc9457.txt", None),
    ("PUB-05", "pagerduty-incident-commander.md", "https://raw.githubusercontent.com/PagerDuty/incident-response-docs/464fc9d3e47e19e9d8da17cec1a41dc09624e95a/docs/training/incident_commander.md", 4255),
    ("PUB-06", "pagerduty-severity-levels.md", "https://raw.githubusercontent.com/PagerDuty/incident-response-docs/464fc9d3e47e19e9d8da17cec1a41dc09624e95a/docs/before/severity_levels.md", 743),
    ("PUB-07", "asvs-5.0.0-v6-authentication.md", "https://raw.githubusercontent.com/OWASP/ASVS/5cf9b032440be53ce345ab3c130fda46ba1ce7a2/5.0/en/0x15-V6-Authentication.md", 3142),
    ("PUB-08", "asvs-4.0.3-v2-authentication.md", "https://raw.githubusercontent.com/OWASP/ASVS/d31389d213b320cc2ef0cb1c30792cc80104d8ff/4.0/en/0x11-V2-Authentication.md", 4688),
    ("PUB-09", "nist-sp-800-218-ssdf-1.1.pdf", "https://nvlpubs.nist.gov/nistpubs/specialpublications/nist.sp.800-218.pdf", None),
    ("PUB-10", "langgraph-graph-api.md", "https://raw.githubusercontent.com/langchain-ai/docs/ba020fb8603ab6480628cad12ef7605a36f89f21/src/oss/langgraph/graph-api.mdx", 3809),
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def validate_content(name: str, data: bytes) -> str | None:
    if not data:
        raise ValueError("The download is empty.")
    if name.endswith(".pdf"):
        if not data.startswith(b"%PDF-"):
            raise ValueError("The file does not have a PDF header.")
        return None
    text = data.decode("utf-8-sig")
    if "\x00" in text or text.lstrip().lower().startswith(("<!doctype html", "<html")):
        raise ValueError("The file is binary text or an HTML error page.")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    assert len("one two\nthree".split()) == 3
    assert sha256(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert len({s[0] for s in SOURCES}) == len({s[1] for s in SOURCES}) == 10
    PUBLIC.mkdir(parents=True, exist_ok=True)
    old = json.loads(INVENTORY.read_text(encoding="utf-8")) if INVENTORY.exists() else {}
    previous = {d["doc_id"]: d for d in old.get("documents", [])}
    documents = []

    def save() -> None:
        write_json(INVENTORY, {
            "word_count_method": "Python str.split() on the entire UTF-8 source, including markup; PDF text counted after extraction.",
            "stop_threshold": "More than 20% deviation from owner's approximate word counts; NIST must have 36 pages.",
            "documents": documents,
        })

    for doc_id, filename, url, expected in SOURCES:
        path = PUBLIC / filename
        try:
            receipt = dict(previous.get(doc_id, {}))
            if not path.exists():
                if not args.download:
                    raise FileNotFoundError("Missing file. No download attempted in local-only mode.")
                request = Request(url, headers={"User-Agent": "chotuBot-corpus-preparation/1.0"})
                with urlopen(request, timeout=90) as response:
                    data = response.read()
                    validate_content(filename, data)
                    receipt = {
                        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                        "resolved_url": response.geturl(),
                        "content_type": response.headers.get("Content-Type"),
                        "etag": response.headers.get("ETag"),
                        "last_modified": response.headers.get("Last-Modified"),
                    }
                with path.open("xb") as output:
                    output.write(data)
            data = path.read_bytes()
            text = validate_content(filename, data)
            digest = sha256(data)
            if receipt.get("sha256") and receipt["sha256"] != digest:
                raise ValueError("Existing file changed since the previous inventory; investigate before proceeding.")
            words = len(text.split()) if text is not None else None
            documents.append({
                **receipt, "doc_id": doc_id, "filename": filename,
                "path": path.relative_to(ROOT).as_posix(), "source_url": url,
                "bytes": len(data), "sha256": digest, "words": words,
                "expected_approximate_words": expected,
            })
            save()
            print(f"{doc_id} | {filename} | {len(data)} bytes | {words} words | {digest}", flush=True)
            if expected is not None and abs(words - expected) / expected > 0.20:
                raise ValueError(f"Word count {words} differs by over 20% from expected approximate count {expected}.")
        except Exception as exc:
            print(f"STOP: {doc_id}\nURL: {url}\nFILE: {path}\nREASON: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1

    # Import the app's real extractor; do not replace it with a similar implementation.
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    sys.path.insert(0, str(ROOT / "backend"))
    from app.rag.extract import validate_and_extract

    pdf_row = next(row for row in documents if row["doc_id"] == "PUB-09")
    pdf_path = ROOT / pdf_row["path"]
    pdf = validate_and_extract(pdf_path.name, pdf_path.read_bytes())
    if pdf.page_count != 36:
        print(f"STOP: NIST has {pdf.page_count} pages, expected 36.", file=sys.stderr)
        return 1
    per_page = {s.location["page"]: len(s.text) for s in pdf.sections}
    pdf_row["pages"] = pdf.page_count
    pdf_row["words"] = sum(len(s.text.split()) for s in pdf.sections)
    pdf_row["characters_per_page"] = [
        {"page": page, "characters": per_page.get(page, 0)}
        for page in range(1, pdf.page_count + 1)
    ]
    save()
    write_json(REVIEW / "nist_extracted_pages.json", {
        "doc_id": "PUB-09", "source_sha256": pdf_row["sha256"],
        "extractor": "app.rag.extract.validate_and_extract",
        "pypdf_version": importlib.metadata.version("pypdf"),
        "pages": [{"page": s.location["page"], "text": s.text} for s in pdf.sections],
    })
    packages = sorted(
        [{"name": d.metadata["Name"], "version": d.version} for d in importlib.metadata.distributions()],
        key=lambda d: d["name"].lower(),
    )
    write_json(REVIEW / "toolchain.json", {
        "python": sys.version, "platform": sys.platform,
        "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "extractor": "backend/app/rag/extract.py",
        "extractor_sha256": sha256((ROOT / "backend/app/rag/extract.py").read_bytes()),
        "packages": packages,
    })
    print("NIST characters per physical PDF page:", pdf_row["characters_per_page"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
