"""Offline checks for the approved artifact and its validation failure paths."""
import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("validate_golden", ROOT / "evals/validate_golden.py")
golden = importlib.util.module_from_spec(spec)
spec.loader.exec_module(golden)


class GoldenDatasetChecks(unittest.TestCase):
    def test_final_artifact_validates_without_git_or_review_builder_imports(self):
        stats = golden.validate()
        self.assertEqual(stats["questions"], 70)
        self.assertEqual(stats["approved"], 70)
        self.assertEqual(stats["unanswerable"], 8)
        self.assertEqual(stats["verbatim_evidence_quotes"], 136)

    def setUp(self):
        self.corpus = {"TEST": {"units": [{"page": None, "text": "# Guide\n\n## Rule\n\nThe limit is 12."}]}}
        self.case = {
            "id": "RAG-001", "question": "What is the stated limit?", "expected_answer": "12",
            "atomic_claims": ["The limit is 12."], "question_type": "exact_identifier_lookup",
            "answerable": True, "difficulty": "easy", "status": "approved",
            "evidence": [{"doc_id": "TEST", "section_path_or_page": "Guide > Rule", "quote": "The limit is 12."}],
        }

    def test_approved_case(self):
        self.assertEqual(golden.validate_cases([self.case], self.corpus)["approved"], 1)

    def test_draft_is_not_golden(self):
        self.case["status"] = "draft"
        with self.assertRaisesRegex(ValueError, "not approved"):
            golden.validate_cases([self.case], self.corpus)

    def test_duplicate_id(self):
        with self.assertRaisesRegex(ValueError, "Duplicate ID"):
            golden.validate_cases([self.case, copy.deepcopy(self.case)], self.corpus)

    def test_duplicate_question(self):
        other = copy.deepcopy(self.case)
        other["id"] = "RAG-002"
        with self.assertRaisesRegex(ValueError, "Duplicate question"):
            golden.validate_cases([self.case, other], self.corpus)

    def test_excluded_document(self):
        self.case["evidence"][0]["doc_id"] = "NEG-01"
        with self.assertRaisesRegex(ValueError, "excluded or unknown"):
            golden.validate_cases([self.case], self.corpus)

    def test_fabricated_quote(self):
        self.case["evidence"][0]["quote"] = "The limit is 99."
        with self.assertRaisesRegex(ValueError, "Quote missing"):
            golden.validate_cases([self.case], self.corpus)

    def test_wrong_heading(self):
        self.case["evidence"][0]["section_path_or_page"] = "Guide > Fiction"
        with self.assertRaisesRegex(ValueError, "Quote missing"):
            golden.validate_cases([self.case], self.corpus)

    def test_repeated_sentence_requires_correct_section(self):
        corpus = {"TEST": {"units": [{"page": None, "text": "# A\n\nSame rule.\n\n# B\n\nSame rule."}]}}
        evidence = {"doc_id": "TEST", "quote": "Same rule.", "section_path_or_page": "B"}
        _, offset = golden.evidence_position(corpus, evidence)
        self.assertEqual(offset, corpus["TEST"]["units"][0]["text"].rindex("Same rule."))

    def test_pdf_requires_physical_page(self):
        corpus = {"TEST": {"units": [{"page": 2, "text": "A fact\n  wraps."}]}}
        evidence = {"doc_id": "TEST", "quote": "A fact\n  wraps.", "section_path_or_page": "PDF page 1"}
        with self.assertRaisesRegex(ValueError, "Quote missing"):
            golden.evidence_position(corpus, evidence)
        evidence["section_path_or_page"] = "PDF page 2"
        golden.evidence_position(corpus, evidence)

    def test_absence_scope_must_cover_corpus(self):
        self.case.update(answerable=False, atomic_claims=[], evidence=[], question_type="unanswerable")
        self.case["absence_check"] = {
            "searched_doc_ids": [], "target_doc_ids": ["TEST"], "search_terms": ["missing"],
            "related_source_checks": [],
        }
        with self.assertRaisesRegex(ValueError, "absence-search scope"):
            golden.validate_cases([self.case], self.corpus)

    def test_fenced_heading_is_not_a_section(self):
        text = "# Real\n\n```\n# Fake\n```\n\nThe limit is 12."
        self.assertEqual(golden.source_location("TEST", text, text.index("The limit")), "Real")

    def test_file_hash_and_repository_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "source.txt").write_bytes(b"actual")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                golden.checked_file(root, "source.txt", golden.sha256(b"changed"))
            with self.assertRaisesRegex(ValueError, "leaves repository"):
                golden.checked_file(root, "../outside.txt", "")


if __name__ == "__main__":
    unittest.main()
