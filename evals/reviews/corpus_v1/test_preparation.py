"""Local preparation checks only: no models, embeddings, retrieval, or scoring."""
from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from prepare_public import ROOT, REVIEW, sha256, validate_content
from make_synthetic_assets import BANNER, SYN, blocks, body, inline
from finalize_corpus import LOCAL, MANIFEST, NEGATIVE, check_preparation_scope, rejection, verify_docx, verify_manifest, write_new_or_identical
from pypdf import PdfReader


class PreparationChecks(unittest.TestCase):
    def test_known_hash(self):
        self.assertEqual(sha256(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_error_pages_and_empty_downloads_are_rejected(self):
        for data in (b"", b"<!DOCTYPE html><html>error</html>", b"<html>not found</html>", b"bad\x00text"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                validate_content("source.md", data)
        with self.assertRaises(ValueError):
            validate_content("source.pdf", b"<html>error</html>")
        self.assertEqual(validate_content("source.md", b"# Real source\n"), "# Real source\n")

    def test_front_matter_and_banner_are_both_required(self):
        self.assertEqual(body("---\nsynthetic: true\n---\n" + BANNER)[0], BANNER)
        for text in ("# Missing metadata", "---\nsynthetic: false\n---\n" + BANNER,
                     "---\nsynthetic: true\n---\n# Missing banner"):
            with self.subTest(text=text), self.assertRaises(AssertionError):
                body(text)

    def test_fenced_headings_are_not_real_headings(self):
        parsed = list(blocks("# A\n\n```\n# not a heading\n```\n\n## B\n\nA fact."))
        self.assertEqual([p[1] for p in parsed if p[0] == "heading"], ["A", "A > B"])
        self.assertEqual(next(p[2] for p in parsed if p[0] == "code"), "# not a heading")

    def test_incident_facts_have_numbered_section_paths(self):
        content, line = body((SYN / "incident-report-014.txt").read_text(encoding="utf-8"))
        parsed = list(blocks(content, line))
        cause = next(p for p in parsed if "root cause was a lease-renewal comparison" in p[2])
        owner = next(p for p in parsed if "Nila Desai is the accountable owner" in p[2])
        self.assertIn("8. ROOT CAUSE AND CONTRIBUTING FACTORS", cause[1])
        self.assertIn("10. CORRECTIVE ACTION OWNERSHIP", owner[1])

    def test_pdf_markup_is_escaped(self):
        self.assertEqual(inline("<x> & `y`"), '&lt;x&gt; &amp; <font name="Courier">y</font>')

    def test_all_recorded_hashes_still_match(self):
        public = json.loads((REVIEW / "public_inventory.json").read_text(encoding="utf-8"))["documents"]
        synthetic = json.loads((REVIEW / "synthetic_inventory.json").read_text(encoding="utf-8"))["documents"]
        licenses = json.loads((REVIEW / "license_inventory.json").read_text(encoding="utf-8"))
        for row in public + synthetic + licenses:
            with self.subTest(path=row["path"]):
                self.assertEqual(sha256((ROOT / row["path"]).read_bytes()), row["sha256"])

    def test_protected_orion_hash_and_tracked_files_are_unchanged(self):
        self.assertEqual(
            sha256((ROOT / "evals/fixtures/phase2/orion-field-notes.md").read_bytes()),
            "1805aa858953f25f1dd67c357bb1ff4243b5c5d1b5fd3b811e35ee6c1c4fa42b",
        )
        subprocess.run(["git", "diff", "--quiet", "HEAD", "--"], cwd=ROOT, check=True)

    def test_all_pdf_prose_and_code_survive_extraction(self):
        pages = json.loads((REVIEW / "atlas_extracted_pages.json").read_text(encoding="utf-8"))["pages"]
        normalize = lambda s: re.sub(r"\s+", " ", s.replace("`", "")).strip()
        extracted = normalize("\n".join(page["text"] for page in pages))
        content, line = body((SYN / "atlas-api-reference.source.md").read_text(encoding="utf-8"))
        for kind, section, text, _ in blocks(content, line):
            if kind in ("prose", "code"):
                with self.subTest(kind=kind, section=section):
                    self.assertIn(normalize(text), extracted)

    def test_negative_docx_is_a_real_self_contained_package(self):
        details = verify_docx((NEGATIVE / "unsupported-format.docx").read_bytes())
        self.assertEqual(details["xml_parts"], 5)
        self.assertEqual(details["zip_crc"], "ok")
        self.assertGreater(details["words"], 0)

    def test_scanned_pdf_contains_an_image_but_no_painted_text(self):
        reader = PdfReader(BytesIO((NEGATIVE / "scanned-image-only.pdf").read_bytes()))
        self.assertEqual(len(reader.pages), 1)
        self.assertEqual(len(reader.pages[0].images), 1)
        self.assertEqual(reader.pages[0].extract_text(), "")
        operators = [op for _, op in reader.pages[0].get_contents().operations]
        self.assertIn(b"Do", operators)
        self.assertFalse(any(op in (b"Tj", b"TJ", b"'", b'"') for op in operators))

    def test_negative_rejections_use_the_actual_app_extractor(self):
        cases = [
            ("unsupported-format.docx", 415, "unsupported_file_type"),
            ("scanned-image-only.pdf", 422, "no_extractable_text"),
            ("malformed.pdf", 422, "unreadable_pdf"),
        ]
        for name, status, code in cases:
            with self.subTest(name=name):
                observed = rejection(name, (NEGATIVE / name).read_bytes())
                self.assertEqual((observed["http_status"], observed["code"]), (status, code))

    def test_existing_different_bytes_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory(dir=LOCAL / "tmp") as folder:
            path = Path(folder) / "owned-test.txt"
            write_new_or_identical(path, b"original")
            write_new_or_identical(path, b"original")
            with self.assertRaises(ValueError):
                write_new_or_identical(path, b"different")
            self.assertEqual(path.read_bytes(), b"original")

    def test_manifest_has_only_the_agreed_searchable_sources(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        expected = {f"PUB-{i:02d}" for i in range(1, 11)} | {
            "SYN-01", "SYN-02-V1.2", "SYN-02-V2.0", "SYN-03", "SYN-04", "SYN-05", "SYN-06", "EXIST-01",
        }
        rows = manifest["documents"]
        self.assertEqual({r["doc_id"] for r in rows if r["counts_for_retrieval"]}, expected)
        self.assertTrue(all(not r["counts_for_retrieval"] for r in rows if r["class"] == "negative"))
        for row in rows:
            for path in row.get("license_files", []):
                self.assertTrue((ROOT / path).is_file())

    def test_document_review_is_owner_approval_not_question_approval(self):
        review = json.loads((REVIEW / "owner_synthetic_review.json").read_text(encoding="utf-8"))
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(review["user_message_verbatim"], "approve go on")
        self.assertIn("Not question approval", review["scope"])
        self.assertEqual(review["document_sha256"],
                         {r["doc_id"]: r["sha256"] for r in manifest["documents"] if r["class"] == "synthetic"})

    def test_manifest_verification_is_read_only(self):
        files = [MANIFEST] + list(NEGATIVE.glob("*")) + list(SYN.glob("*"))
        before = {p: p.read_bytes() for p in files if p.is_file()}
        verify_manifest()
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        check_preparation_scope()


if __name__ == "__main__":
    unittest.main(verbosity=2)
