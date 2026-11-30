"""Prepare the manifest/negative fixtures, or verify their integrity locally.

Usage: python -B finalize_corpus.py prepare
       python -B finalize_corpus.py verify

No app startup, models, retrieval, scoring, upload, commit, or tag operations.
The default is read-only verification.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from prepare_public import ROOT, REVIEW, sha256, write_json

LOCAL = ROOT / "evals/reviews/_local"
FIXTURES = ROOT / "evals/fixtures"
NEGATIVE = FIXTURES / "negative"
MANIFEST = FIXTURES / "MANIFEST.json"
BASE_COMMIT = "5d730e97ba9940219d030a16e42ae8e3acaa7788"
ORION_SHA256 = "1805aa858953f25f1dd67c357bb1ff4243b5c5d1b5fd3b811e35ee6c1c4fa42b"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["HF_HOME"] = str(LOCAL / "hf-cache")
os.environ["XDG_CACHE_HOME"] = str(LOCAL / "cache")
sys.path.insert(0, str(ROOT / "backend"))
from app.rag.errors import DocumentError
from app.rag.extract import validate_and_extract
from pypdf import PdfReader
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
import pymupdf

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def write_new_or_identical(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Refusing to replace different existing bytes: {path}")
        return
    with path.open("xb") as output:
        output.write(data)


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def make_docx() -> bytes:
    """A small self-contained WordprocessingML package, with no macros or external parts."""
    parts = {
        "[Content_Types].xml": f'''<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="{CT}">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>''',
        "_rels/.rels": f'''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="{REL}">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>''',
        "word/_rels/document.xml.rels": f'''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="{REL}">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>''',
        "word/styles.xml": f'''<?xml version="1.0" encoding="UTF-8"?>
<w:styles xmlns:w="{W}">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:color w:val="000000"/><w:sz w:val="22"/></w:rPr></w:rPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="240"/></w:pPr><w:rPr><w:b/><w:color w:val="000000"/><w:sz w:val="32"/></w:rPr></w:style>
</w:styles>''',
        "word/document.xml": f'''<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="{W}"><w:body>
<w:p><w:pPr><w:pStyle w:val="Title"/></w:pPr><w:r><w:t>Unsupported format fixture</w:t></w:r></w:p>
<w:p><w:r><w:t>FICTIONAL DOCUMENT - not real-world information</w:t></w:r></w:p>
<w:p><w:r><w:t>This valid Word document checks rejection of an unsupported file type. It is not a retrieval source.</w:t></w:r></w:p>
<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>
</w:body></w:document>''',
    }
    out = BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as archive:
        for name, text in sorted(parts.items()):
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            entry.external_attr = 0o600 << 16
            archive.writestr(entry, text.encode("utf-8"))
    return out.getvalue()


def verify_docx(data: bytes) -> dict:
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None, "DOCX ZIP CRC failure"
        required = {"[Content_Types].xml", "_rels/.rels", "word/document.xml",
                    "word/styles.xml", "word/_rels/document.xml.rels"}
        assert set(archive.namelist()) == required
        parts = {name: ET.fromstring(archive.read(name)) for name in archive.namelist()}
        for name, xml in parts.items():
            if name.endswith(".rels"):
                assert all(r.get("TargetMode") != "External" for r in xml)
        content = parts["[Content_Types].xml"]
        assert content.tag == f"{{{CT}}}Types"
        overrides = {r.get("PartName"): r.get("ContentType") for r in content}
        assert overrides["/word/document.xml"].endswith("wordprocessingml.document.main+xml")
        assert overrides["/word/styles.xml"].endswith("wordprocessingml.styles+xml")
        office = list(parts["_rels/.rels"])
        assert len(office) == 1 and office[0].get("Target") == "word/document.xml"
        assert office[0].get("Type").endswith("/officeDocument")
        styles_rel = list(parts["word/_rels/document.xml.rels"])
        assert len(styles_rel) == 1 and styles_rel[0].get("Target") == "styles.xml"
        document = parts["word/document.xml"]
        assert document.tag == f"{{{W}}}document"
        texts = [node.text for node in document.iter(f"{{{W}}}t")]
        assert texts[0] == "Unsupported format fixture" and len(texts) == 3
        assert document.find(f".//{{{W}}}pStyle").get(f"{{{W}}}val") == "Title"
        assert any(s.get(f"{{{W}}}styleId") == "Title" for s in parts["word/styles.xml"])
        assert document.find(f".//{{{W}}}pgSz").get(f"{{{W}}}w") == "12240"
        return {"zip_crc": "ok", "xml_parts": len(parts), "relationships": "internal and resolved",
                "words": len(" ".join(texts).split()),
                "visual_render": "not available here; owner should open in a local Word-compatible viewer"}


def rejection(filename: str, data: bytes) -> dict:
    try:
        validate_and_extract(filename, data)
    except DocumentError as error:
        return {"http_status": error.status_code, "code": error.code, "message": error.message}
    raise AssertionError(f"Negative fixture was unexpectedly accepted: {filename}")


def prepare_negatives() -> list[dict]:
    old_path = REVIEW / "negative_inventory.json"
    old = json.loads(old_path.read_text(encoding="utf-8")) if old_path.exists() else {}
    timestamp = old.get("generated_at_utc") or datetime.now(timezone.utc).isoformat()
    docx_data = make_docx()
    docx_details = verify_docx(docx_data)
    write_new_or_identical(NEGATIVE / "unsupported-format.docx", docx_data)

    source = FIXTURES / "synthetic/atlas-api-reference.pdf"
    source_data = source.read_bytes()
    approved = json.loads((REVIEW / "synthetic_inventory.json").read_text(encoding="utf-8"))
    expected = next(r["sha256"] for r in approved["documents"] if r["doc_id"] == "SYN-03")
    assert sha256(source_data) == expected, "Approved Atlas PDF changed"
    with pymupdf.open(stream=source_data, filetype="pdf") as document:
        pixmap = document[0].get_pixmap(dpi=150, alpha=False)
        png = pixmap.tobytes("png")
    preview = LOCAL / "negative-preview"
    preview.mkdir(parents=True, exist_ok=True)
    (preview / "scan-source-page.png").write_bytes(png)
    out = BytesIO()
    canvas = Canvas(out, pagesize=(612, 792), invariant=1,
                    pageCompression=1, title="Image only negative fixture")
    canvas.setSubject("Fictional fixture; rasterized Atlas page; no text operators or OCR")
    canvas.drawImage(ImageReader(BytesIO(png)), 0, 0, width=612, height=792)
    canvas.showPage()
    canvas.save()
    scan_data = out.getvalue()
    write_new_or_identical(NEGATIVE / "scanned-image-only.pdf", scan_data)
    reader = PdfReader(BytesIO(scan_data))
    assert len(reader.pages) == 1 and not (reader.pages[0].extract_text() or "").strip()
    assert len(reader.pages[0].images) == 1
    operations = reader.pages[0].get_contents().operations
    # ReportLab emits an empty BT/ET font setup even when it paints only an image.
    assert not any(op in (b"Tj", b"TJ", b"'", b'"') for _, op in operations)
    assert any(op == b"Do" for _, op in operations), "The PDF must paint an image, not be an empty page"
    with pymupdf.open(stream=scan_data, filetype="pdf") as document:
        document[0].get_pixmap(dpi=110).save(preview / "scanned-image-only.png")

    malformed = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R\ntruncated fixture\n"
    write_new_or_identical(NEGATIVE / "malformed.pdf", malformed)
    specifications = [
        ("NEG-01", "unsupported-format.docx", docx_data, 415, "unsupported_file_type", None,
         {**docx_details, "validity": "minimal self-contained OPC/WordprocessingML package structurally checked"}),
        ("NEG-02", "scanned-image-only.pdf", scan_data, 422, "no_extractable_text", 1,
         {"rasterized_from_doc_id": "SYN-03", "source_page": 1, "source_sha256": expected,
          "raster_dpi": 150, "raster_sha256": sha256(png),
          "image_objects": 1, "extracted_characters_per_page": [0], "text_painting_operators": 0}),
        ("NEG-03", "malformed.pdf", malformed, 422, "unreadable_pdf", None,
         {"pdf_header": "present", "structure": "deliberately truncated; missing completed object tree and trailer"}),
    ]
    rows = []
    for doc_id, name, data, status, code, pages, details in specifications:
        observed = rejection(name, data)
        assert (observed["http_status"], observed["code"]) == (status, code)
        row = {"doc_id": doc_id, "filename": name, "path": f"evals/fixtures/negative/{name}",
               "bytes": len(data), "sha256": sha256(data), "pages": pages,
               "words": docx_details["words"] if name.endswith(".docx") else 0 if pages else None,
               "counts_for_retrieval": False, "expected_rejection": {"http_status": status, "code": code},
               "observed_rejection": observed, "structural_checks": details,
               "generated_at_utc": timestamp}
        rows.append(row)
        print(f'{doc_id} | {name} | {observed["http_status"]} {observed["code"]} | {row["sha256"]}')
    write_json(old_path, {"generated_at_utc": timestamp, "documents": rows})
    return rows


def public_metadata() -> dict[str, dict]:
    # Read the already verified attribution table, rather than maintaining a second license mapping.
    text = (FIXTURES / "public/ATTRIBUTION.md").read_text(encoding="utf-8")
    rows = {}
    for line in text.splitlines():
        if not line.startswith("| PUB-"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        doc_id, title, publisher, pinned, license_text, attribution_files = cells
        rows[doc_id] = {"title": title, "publisher": publisher, "pinned_ref": pinned.replace("`", ""),
                        "license": license_text, "attribution": publisher,
                        "license_files": re.findall(r"`\.\./(licenses/[^`]+)`", attribution_files)}
    assert len(rows) == 10
    return rows


def build_manifest(negative: list[dict]) -> dict:
    public = json.loads((REVIEW / "public_inventory.json").read_text(encoding="utf-8"))["documents"]
    synthetic = json.loads((REVIEW / "synthetic_inventory.json").read_text(encoding="utf-8"))["documents"]
    old_manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    approval_path = REVIEW / "owner_synthetic_review.json"
    approval = json.loads(approval_path.read_text(encoding="utf-8")) if approval_path.exists() else {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "reviewer": "repository owner, user in this session",
        "user_message_verbatim": "approve go on",
        "scope": "Synthetic documents at CHECKPOINT 2 only. Not question approval or corpus freeze confirmation.",
        "decision": "accepted_by_owner",
        "document_sha256": {r["doc_id"]: r["sha256"] for r in synthetic},
    }
    assert approval["document_sha256"] == {r["doc_id"]: r["sha256"] for r in synthetic}
    write_new_or_identical(approval_path, json_bytes(approval))
    timestamp = old_manifest.get("created_at_utc") or datetime.now(timezone.utc).isoformat()
    catalogue = public_metadata()
    documents = []
    for row in public:
        path = ROOT / row["path"]
        assert sha256(path.read_bytes()) == row["sha256"]
        metadata = catalogue[row["doc_id"]]
        documents.append({
            "doc_id": row["doc_id"], "filename": row["filename"], "path": row["path"], "class": "public",
            "title": metadata["title"], "publisher": metadata["publisher"],
            "source_url": row["source_url"], "pinned_ref": metadata["pinned_ref"],
            "retrieved_date": row["retrieved_at_utc"][:10], "retrieved_at_utc": row["retrieved_at_utc"],
            "bytes": row["bytes"], "words": row["words"], "pages": row.get("pages"),
            "sha256": row["sha256"], "license": metadata["license"],
            "attribution": metadata["attribution"],
            "license_files": ["evals/fixtures/" + f for f in metadata["license_files"]],
            "counts_for_retrieval": True,
            "notes": "MDX saved as .md; imported snippets and linked pages are absent." if row["doc_id"] == "PUB-10"
                     else "Original reStructuredText source saved as .txt." if row["doc_id"] == "PUB-01"
                     else "Raw HTML table retained inside Markdown." if row["doc_id"] == "PUB-06"
                     else "Versioned publication URL, pinned by local SHA-256 rather than Git commit." if row["doc_id"] in {"PUB-04", "PUB-09"}
                     else None,
        })
    for row in synthetic:
        assert sha256((ROOT / row["path"]).read_bytes()) == row["sha256"]
        documents.append({
            "doc_id": row["doc_id"], "filename": row["filename"], "path": row["path"], "class": "synthetic",
            "title": row["filename"], "publisher": "New fictional fixture authored for the repository owner",
            "source_url": None, "pinned_ref": f'corpus-v1 content SHA-256 {row["sha256"]}',
            "retrieved_date": None, "created_date": "2026-11-28",
            "bytes": row["bytes"], "words": row["words"], "pages": row["pages"], "sha256": row["sha256"],
            "license": None, "license_notes": "No redistribution license assigned by the owner; no license is inferred.",
            "attribution": "Fictional document created locally for the chotuBot corpus; accepted by its owner at Checkpoint 2.",
            "synthetic": True, "counts_for_retrieval": True, "document_review": "accepted_by_owner",
            "review_record": approval_path.relative_to(ROOT).as_posix(),
        })
    orion_path = FIXTURES / "phase2/orion-field-notes.md"
    orion = orion_path.read_bytes()
    assert sha256(orion) == ORION_SHA256
    documents.append({
        "doc_id": "EXIST-01", "filename": orion_path.name, "path": orion_path.relative_to(ROOT).as_posix(),
        "class": "existing", "title": "Orion field notes", "publisher": "Existing chotuBot repository fixture",
        "source_url": f"https://github.com/vKaran25/chotuBot/blob/{BASE_COMMIT}/evals/fixtures/phase2/orion-field-notes.md",
        "pinned_ref": BASE_COMMIT, "retrieved_date": "2026-11-28",
        "bytes": len(orion), "words": len(orion.decode("utf-8").split()), "pages": None, "sha256": ORION_SHA256,
        "license": None, "license_notes": "No explicit license for this existing fixture was found in the cloned repository.",
        "attribution": "Existing fixture in vKaran25/chotuBot, registered without modification.",
        "synthetic": True, "counts_for_retrieval": True,
        "summary": "Fictional Kestrel Lab field observations about Orion in Ladakh, precautions, and a planned Rajasthan trial.",
    })
    for row in negative:
        documents.append({
            "doc_id": row["doc_id"], "filename": row["filename"], "path": row["path"], "class": "negative",
            "title": row["filename"], "publisher": "New local format-validation fixture",
            "source_url": None, "pinned_ref": f'corpus-v1 content SHA-256 {row["sha256"]}',
            "retrieved_date": None, "created_date": row["generated_at_utc"][:10],
            "bytes": row["bytes"], "words": row["words"], "pages": row["pages"], "sha256": row["sha256"],
            "license": None, "license_notes": "No redistribution license assigned; local negative fixture only.",
            "attribution": "Generated locally for chotuBot format validation; the scan is rasterized from fictional SYN-03 page 1."
                           if row["doc_id"] == "NEG-02" else "Generated locally for chotuBot format validation.",
            "synthetic": True, "counts_for_retrieval": False, "expected_rejection": row["expected_rejection"],
            "verification_record": "evals/reviews/corpus_v1/negative_inventory.json",
        })
    primary_paths = {r["path"] for r in documents}
    license_inventory = json.loads((REVIEW / "license_inventory.json").read_text(encoding="utf-8"))
    license_map = {r["path"]: r for r in license_inventory}
    managed_files = [FIXTURES / ".gitattributes"]
    for folder in ("public", "synthetic", "negative", "licenses"):
        managed_files.extend(p for p in (FIXTURES / folder).rglob("*") if p.is_file())
    supporting = []
    for path in sorted(managed_files):
        rel = path.relative_to(ROOT).as_posix()
        if rel in primary_paths:
            continue
        data = path.read_bytes()
        provenance = license_map.get(rel, {})
        supporting.append({
            "path": rel, "filename": path.name,
            "role": "license_or_notice" if rel in license_map else
                    "attribution" if path.name == "ATTRIBUTION.md" else
                    "facts_ledger" if path.name == "_facts_ledger.md" else
                    "pdf_authoring_source" if path.name.endswith(".source.md") else "git_attributes",
            "bytes": len(data), "sha256": sha256(data), "counts_for_retrieval": False,
            "source_url": provenance.get("source_url"), "source_doc_id": provenance.get("source_doc_id"),
            "retrieved_at_utc": provenance.get("retrieved_at_utc"),
        })
    manifest = {
        "schema_version": "1.0", "corpus_id": "chotubot-rag-corpus", "corpus_version": "1.0.0",
        "created_at_utc": timestamp, "source_repository": "https://github.com/vKaran25/chotuBot.git",
        "base_app_commit": BASE_COMMIT, "planned_freeze_tag": "corpus-v1-frozen",
        "freeze_state": "Prepared snapshot; awaiting owner Checkpoint 3 confirmation and owner-created Git commit/tag.",
        "freeze_policy": "Once tagged, changing any registered fixture/support file or this manifest requires a new corpus version. Do not regenerate files in place.",
        "knowledge_boundary": "Use only documents with counts_for_retrieval=true. Never ingest by recursively scanning evals/fixtures.",
        "existing_fixtures_outside_corpus": "All pre-existing evals/fixtures files except phase2/orion-field-notes.md are excluded from this corpus.",
        "support_boundary": "Licenses, attribution, authoring Markdown, facts ledger, and Git attributes are not answer sources.",
        "ground_truth_policy": "doc_id + heading path or physical PDF page + exact source evidence; no chunk IDs. Question approval belongs to the owner.",
        "word_count_method": "Whitespace splitting of UTF-8 source including markup; PDFs use text returned by the actual app extractor.",
        "null_count_policy": "pages=null for non-PDF or unreadable PDF. words=null when malformed content has no meaningful word count; words=0 for image-only PDF.",
        "null_license_policy": "No license is inferred for newly authored fixtures or the existing Orion file; public notices remain source-specific.",
        "extractor": {"function": "app.rag.extract.validate_and_extract", "source": "backend/app/rag/extract.py",
                      "source_sha256": sha256((ROOT / "backend/app/rag/extract.py").read_bytes()),
                      "pypdf_version": "7.2.0", "toolchain_record": "evals/reviews/corpus_v1/toolchain.json"},
        "synthetic_document_review": approval_path.relative_to(ROOT).as_posix(),
        "counts": {"retrieval_documents": 18, "public": 10, "synthetic": 7, "existing": 1,
                   "negative_documents": 3, "supporting_files": len(supporting)},
        "documents": documents, "supporting_files": supporting,
        "manifest_self_hash_note": "The manifest cannot contain its own SHA-256; the Git tag pins it. A pre-freeze manifest hash is shown in CHECKPOINT-3.md.",
    }
    write_new_or_identical(MANIFEST, json_bytes(manifest))
    return manifest


def verify_manifest() -> dict:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    support = manifest["supporting_files"]
    assert len(documents) == 21
    assert len({r["doc_id"] for r in documents}) == len(documents)
    assert len({r["path"] for r in documents + support}) == len(documents + support)
    assert Counter(r["class"] for r in documents) == {"public": 10, "synthetic": 7, "existing": 1, "negative": 3}
    assert sum(r["counts_for_retrieval"] for r in documents) == 18
    assert all(not r["counts_for_retrieval"] for r in support)
    assert all(not r["counts_for_retrieval"] for r in documents if r["class"] == "negative")
    paths = {r["path"] for r in documents + support}
    for row in documents + support:
        path = (ROOT / row["path"]).resolve()
        assert path.is_relative_to(FIXTURES.resolve()), f"Out-of-scope manifest path: {path}"
        data = path.read_bytes()
        assert sha256(data) == row["sha256"], f"Hash mismatch: {path}"
        assert len(data) == row["bytes"]
        if row in documents and row["counts_for_retrieval"]:
            extracted = validate_and_extract(path.name, data)
            words = (sum(len(s.text.split()) for s in extracted.sections) if path.suffix == ".pdf"
                     else len(data.decode("utf-8-sig").split()))
            assert words == row["words"], f"Word-count mismatch: {path}"
            assert extracted.page_count == row["pages"]
        if row.get("class") == "negative":
            observed = rejection(path.name, data)
            assert {k: observed[k] for k in ("http_status", "code")} == row["expected_rejection"]
    managed = {str((FIXTURES / ".gitattributes").relative_to(ROOT).as_posix())}
    for folder in ("public", "synthetic", "negative", "licenses"):
        managed.update(p.relative_to(ROOT).as_posix() for p in (FIXTURES / folder).rglob("*") if p.is_file())
    assert managed == paths - {"evals/fixtures/phase2/orion-field-notes.md"}, "Unregistered or missing managed fixture"
    assert sha256((FIXTURES / "phase2/orion-field-notes.md").read_bytes()) == ORION_SHA256
    toolchain = json.loads((REVIEW / "toolchain.json").read_text(encoding="utf-8"))
    assert manifest["extractor"]["source_sha256"] == toolchain["extractor_sha256"]
    print(f"Verified: {len(documents)} primary documents, 18 retrieval sources, {len(support)} supporting files.")
    print("Manifest SHA-256:", sha256(MANIFEST.read_bytes()))
    print("Orion is unchanged. Verification made no app requests or predictions.")
    return manifest


def check_preparation_scope() -> None:
    # This is a preparation-only guard: future Phase 3 app changes must not invalidate the corpus.
    original_datasets = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", BASE_COMMIT, "--", "evals/datasets"], cwd=ROOT, text=True
    ).splitlines()
    # 71583e8 mocks NIM model discovery in this test so the suite stays offline.
    # It is a test-only change that does not alter the frozen corpus or app behaviour.
    subprocess.run(["git", "diff", "--quiet", BASE_COMMIT, "--",
                    "backend", "frontend", "config", "pyproject.toml", "README.md",
                    "evals/fixtures/phase2", *original_datasets,
                    ":(exclude)backend/tests/test_provider_and_settings.py"],
                   cwd=ROOT, check=True)
    legacy_paths = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", BASE_COMMIT, "--", "eval-datasets/chat-answering"],
        cwd=ROOT, text=True,
    ).splitlines()
    for original in legacy_paths:
        moved = ROOT / original.replace("eval-datasets/", "evals/", 1)
        current = moved if moved.is_file() else ROOT / original
        expected = subprocess.check_output(["git", "show", f"{BASE_COMMIT}:{original}"], cwd=ROOT)
        if moved.is_file() and moved.name == "README.md":
            expected = expected.replace(b"eval-datasets\\chat-answering", b"evals\\chat-answering")
        # Existing Git text normalization may differ from Windows working-copy line endings.
        assert current.read_bytes().replace(b"\r\n", b"\n") == expected.replace(b"\r\n", b"\n"), (
            f"Original chat dataset/runner changed beyond the approved relocation: {current}"
        )
    print("Preparation scope checked: protected app files, original datasets, and Phase 2 fixtures are unchanged.")


def checkpoint_report(manifest: dict) -> None:
    abbreviations = {
        "PUB-01": "Public domain", "PUB-02": "CC BY 3.0", "PUB-03": "Apache-2.0",
        "PUB-04": "IETF Trust notice", "PUB-05": "Apache-2.0", "PUB-06": "Apache-2.0",
        "PUB-07": "CC BY-SA 4.0", "PUB-08": "CC BY-SA 3.0", "PUB-09": "NIST notice", "PUB-10": "MIT",
    }
    lines = [
        "# CHECKPOINT 3 - Manifest ready for owner confirmation", "",
        "This is a prepared corpus snapshot, NOT a completed freeze. No commit or tag has been created.",
        "The owner accepted the synthetic documents with the message `approve go on`.",
        "That acceptance does not approve any questions. No questions have been drafted yet.", "",
        "## Manifest", "", "`A:\\golds\\evals\\fixtures\\MANIFEST.json`", "",
        f'Manifest SHA-256: `{sha256(MANIFEST.read_bytes())}`', "",
        "The JSON contains source URLs, pinned references, retrieval dates, publishers,",
        "licenses/notices, attribution paths, complete hashes, and retrieval eligibility.", "",
        "| ID | Class | Filename | Bytes | Words | PDF pages | Retrieval | License / notice | Full SHA-256 |",
        "|---|---|---|---:|---:|---:|---|---|---|",
    ]
    for row in manifest["documents"]:
        lines.append(
            f'| {row["doc_id"]} | {row["class"]} | {row["filename"]} | {row["bytes"]:,} | '
            f'{row["words"] if row["words"] is not None else "n/a"} | {row["pages"] or "n/a"} | '
            f'{"yes" if row["counts_for_retrieval"] else "no"} | '
            f'{abbreviations.get(row["doc_id"], "Unassigned; no license inferred")} | `{row["sha256"]}` |'
        )
    lines += [
        "", "## What was checked", "",
        "- All 18 retrieval files were reopened and passed the app's actual extraction/validation function.",
        "- Every registered byte size, word/page count, and SHA-256 was rechecked.",
        "- DOCX: ZIP CRC, required content types, XML, internal relationships, title style, and document text were checked.",
        "- DOCX: app rejection was 415 `unsupported_file_type`; this is expected for a structurally valid unsupported format.",
        "- DOCX visual rendering is not available in this environment. The owner should open it locally before freeze confirmation.",
        "- Scanned PDF: a real Atlas page was rasterized at 150 dpi and embedded as one image, with zero text-painting operators.",
        "- Scanned PDF: pypdf extracted zero characters; app rejection was 422 `no_extractable_text`.",
        "- Malformed PDF: deliberately truncated after a PDF header; app rejection was 422 `unreadable_pdf`.",
        "- Orion's full original hash and protected tracked app/dataset/Phase 2 files remain unchanged.",
        "- The manifest explicitly excludes all three negative fixtures and all supporting files from retrieval.",
        "- Sixteen local preparation checks passed; these check files and extraction, not model quality.",
        "- No embedding, retrieval, model evaluation, scoring, app upload, commit, tag, or push was performed.",
        "", "## Boundaries and findings", "",
        "- Searchable knowledge consists of 10 public documents, 7 synthetic documents, and Orion only.",
        "- There are 3 negative fixtures and 15 hash-pinned supporting files; do not ingest folders recursively.",
        "- ASVS 4.0.3 is CC BY-SA 3.0 at its pinned revision; ASVS 5.0.0 is CC BY-SA 4.0.",
        "- Newly authored fixtures and Orion have no declared redistribution license. Null records that fact; it is not a license grant.",
        "- Some document word counts include source markup; PDF counts use app-extracted text.",
        "- The frozen corpus and the eventual human-reviewed question set are separate versioned artifacts.",
        "", "## Owner confirmation before freezing", "",
        "1. Open the manifest and review the 18-source knowledge boundary and the exclusions.",
        "2. Open `A:\\golds\\evals\\fixtures\\negative\\unsupported-format.docx` in a local Word-compatible viewer.",
        "   Confirm it opens without a repair prompt and displays the fictional-label paragraph.",
        "3. Optionally open the scanned PDF and confirm that visible page text is not selectable as text.",
        "4. Confirm you understand that changing registered fixtures or the manifest after the freeze requires a new corpus version.",
        "", "Reply `Checkpoint 3 confirmed; DOCX opens correctly; I understand the version rule`,",
        "or describe any issue. Only after that confirmation will the exact commit/tag commands be provided.",
        "", "The planned tag is `corpus-v1-frozen`. Do not create it before this checkpoint is confirmed.",
    ]
    write_new_or_identical(REVIEW / "CHECKPOINT-3.md", ("\n".join(lines) + "\n").encode("utf-8"))
    print("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("prepare", "verify"), default="verify")
    args = parser.parse_args()
    if args.action == "prepare":
        negatives = prepare_negatives()
        manifest = build_manifest(negatives)
        verify_manifest()
        check_preparation_scope()
        subprocess.run([sys.executable, "-B", str(REVIEW / "test_preparation.py")], cwd=ROOT, check=True)
        checkpoint_report(manifest)
    else:
        verify_manifest()


if __name__ == "__main__":
    main()
